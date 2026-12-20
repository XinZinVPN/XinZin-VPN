import json
import os
import shutil
import subprocess
import tempfile
from urllib.parse import parse_qs, urlsplit

from outbounds import VALID_FINGERPRINTS, first, get_userinfo, is_true
from parsers import decode_vmess

XRAY_NETWORKS = {"": "tcp", "tcp": "tcp", "none": "tcp", "raw": "tcp", "ws": "ws", "grpc": "grpc", "httpupgrade": "httpupgrade", "xhttp": "xhttp", "splithttp": "xhttp"}


def parse_extra(value):
    if not value:
        return None
    try:
        data = json.loads(value) if isinstance(value, str) else value
    except ValueError:
        return None
    return data if isinstance(data, dict) and data else None


def build_stream(network, security, fields):
    if network not in XRAY_NETWORKS:
        raise ValueError("xray transport " + network)
    kind = XRAY_NETWORKS[network]
    stream = {"network": kind}
    path = fields.get("path") or "/"
    host = fields.get("host") or ""
    if kind == "ws":
        settings = {"path": path}
        if host:
            settings["headers"] = {"Host": host}
        stream["wsSettings"] = settings
    elif kind == "grpc":
        stream["grpcSettings"] = {"serviceName": fields.get("service") or ""}
    elif kind == "httpupgrade":
        settings = {"path": path}
        if host:
            settings["host"] = host
        stream["httpupgradeSettings"] = settings
    elif kind == "tcp" and fields.get("header") == "http":
        hosts = [item.strip() for item in host.split(",") if item.strip()]
        request = {"version": "1.1", "method": "GET", "path": [item for item in path.split(",") if item] or ["/"]}
        if hosts:
            request["headers"] = {"Host": hosts}
        stream["tcpSettings"] = {"header": {"type": "http", "request": request}}
    elif kind == "xhttp":
        settings = {"path": path, "mode": fields.get("mode") or "auto"}
        if host:
            settings["host"] = host
        extra = parse_extra(fields.get("extra"))
        if extra:
            settings["extra"] = extra
        stream["xhttpSettings"] = settings
    fingerprint = (fields.get("fp") or "").lower()
    if fingerprint not in VALID_FINGERPRINTS:
        fingerprint = ""
    if security == "reality":
        if not fields.get("pbk"):
            raise ValueError("reality without key")
        if not fields.get("sni"):
            raise ValueError("reality without sni")
        stream["security"] = "reality"
        stream["realitySettings"] = {
            "serverName": fields["sni"],
            "fingerprint": fingerprint or "chrome",
            "publicKey": fields["pbk"],
            "shortId": fields.get("sid") or "",
            "spiderX": fields.get("spx") or "",
        }
    elif security == "tls":
        settings = {}
        if fields.get("sni"):
            settings["serverName"] = fields["sni"]
        if fingerprint:
            settings["fingerprint"] = fingerprint
        alpn = [item for item in (fields.get("alpn") or "").split(",") if item]
        if alpn:
            settings["alpn"] = alpn
        if fields.get("insecure"):
            settings["allowInsecure"] = True
        stream["security"] = "tls"
        stream["tlsSettings"] = settings
    elif security == "none":
        stream["security"] = "none"
    else:
        raise ValueError("security " + security)
    return stream


def build_vmess_xray(link, tag):
    data = decode_vmess(link.split("://", 1)[1].split("#", 1)[0])
    security = "tls" if str(data.get("tls", "")).lower() in ("tls", "1", "true") else "none"
    host = str(data.get("host") or "")
    fields = {
        "path": str(data.get("path") or ""),
        "host": host,
        "service": str(data.get("path") or ""),
        "mode": str(data.get("mode") or ""),
        "extra": data.get("extra"),
        "sni": str(data.get("sni") or host),
        "fp": str(data.get("fp") or ""),
        "alpn": str(data.get("alpn") or ""),
        "insecure": is_true(data.get("allowInsecure", "")),
        "header": str(data.get("type") or "none").lower(),
    }
    stream = build_stream(str(data.get("net") or "tcp").lower(), security, fields)
    user = {"id": str(data["id"]).strip(), "alterId": int(data.get("aid") or 0), "security": str(data.get("scy") or "auto")}
    return {
        "tag": tag,
        "protocol": "vmess",
        "settings": {"vnext": [{"address": str(data["add"]).strip(), "port": int(data["port"]), "users": [user]}]},
        "streamSettings": stream,
    }


def build_xray_outbound(link, tag):
    scheme = link.split("://", 1)[0].lower()
    if scheme == "vmess":
        return build_vmess_xray(link, tag)
    if scheme not in ("vless", "trojan"):
        raise ValueError("protocol " + scheme)
    parts = urlsplit(link)
    params = parse_qs(parts.query)
    if not parts.hostname or not parts.port:
        raise ValueError("no host")
    network = first(params, "type", "tcp").lower()
    security = first(params, "security", "tls" if scheme == "trojan" else "none").lower()
    fields = {
        "path": first(params, "path"),
        "host": first(params, "host"),
        "service": first(params, "serviceName") or first(params, "path"),
        "mode": first(params, "mode"),
        "extra": first(params, "extra"),
        "sni": first(params, "sni") or first(params, "peer") or first(params, "host"),
        "fp": first(params, "fp"),
        "alpn": first(params, "alpn"),
        "insecure": is_true(first(params, "allowInsecure")) or is_true(first(params, "insecure")),
        "pbk": first(params, "pbk"),
        "sid": first(params, "sid"),
        "spx": first(params, "spx"),
        "header": first(params, "headerType").lower(),
    }
    stream = build_stream(network, security, fields)
    secret = get_userinfo(parts)
    if scheme == "vless":
        user = {"id": secret, "encryption": "none"}
        flow = first(params, "flow")
        if flow.endswith("-udp443"):
            flow = flow[:-7]
        if flow and flow != "none" and stream["network"] == "tcp" and stream["security"] in ("tls", "reality"):
            user["flow"] = flow
        settings = {"vnext": [{"address": parts.hostname, "port": parts.port, "users": [user]}]}
    else:
        settings = {"servers": [{"address": parts.hostname, "port": parts.port, "password": secret}]}
    return {"tag": tag, "protocol": scheme, "settings": settings, "streamSettings": stream}


def check_config(outbounds):
    return {
        "log": {"loglevel": "none"},
        "inbounds": [{"tag": "in-0", "listen": "127.0.0.1", "port": 20000, "protocol": "http", "settings": {}}],
        "outbounds": outbounds + [{"tag": "direct", "protocol": "freedom"}],
    }


def run_check(outbounds):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
        json.dump(check_config(outbounds), handle)
        path = handle.name
    try:
        result = subprocess.run(["xray", "run", "-test", "-c", path], capture_output=True, text=True, timeout=120)
    finally:
        os.remove(path)
    lines = (result.stdout + "\n" + result.stderr).strip().splitlines()
    message = lines[-1] if lines else ""
    if "infra/conf:" in message:
        message = message.split("infra/conf:", 1)[1].strip()
    return result.returncode == 0, message


def filter_valid_xray(outbounds):
    if not outbounds:
        return [], []
    if shutil.which("xray") is None:
        return [], [(outbound, "xray is not installed") for outbound in outbounds]
    return bisect(outbounds)


def bisect(outbounds):
    ok, message = run_check(outbounds)
    if ok:
        return outbounds, []
    if len(outbounds) == 1:
        return [], [(outbounds[0], message)]
    middle = len(outbounds) // 2
    good_left, bad_left = bisect(outbounds[:middle])
    good_right, bad_right = bisect(outbounds[middle:])
    return good_left + good_right, bad_left + bad_right
