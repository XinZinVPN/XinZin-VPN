import base64
import json
import re
from urllib.parse import parse_qsl, quote, unquote

from parsers import decode_vmess

ALLOWED_SCHEMES = {"vless", "trojan", "ss", "vmess", "hysteria2", "tuic"}
VALID_FINGERPRINTS = {"chrome", "firefox", "edge", "safari", "360", "qq", "ios", "android", "random", "randomized"}
HOST_PATTERN = re.compile(r"^[A-Za-z0-9_]([A-Za-z0-9_-]*[A-Za-z0-9_])?(\.[A-Za-z0-9_]([A-Za-z0-9_-]*[A-Za-z0-9_])?)*$")
HOST_PREFIX = re.compile(r"[A-Za-z0-9_.-]+")


def is_true(value):
    return str(value).strip().lower() in ("1", "true", "yes")


def clean_host(value):
    for _ in range(3):
        decoded = unquote(value)
        if decoded == value:
            break
        value = decoded
    match = HOST_PREFIX.match(value)
    if not match:
        return ""
    host = match.group(0).strip(".")
    if len(host) > 253 or not HOST_PATTERN.match(host):
        return ""
    return host


def split_link(link):
    base = link.split("#", 1)[0]
    head, _, query = base.partition("?")
    params = {}
    for key, value in parse_qsl(query, keep_blank_values=True):
        params.setdefault(key, value)
    return head, params


def join_link(head, pairs):
    query = "&".join(key + "=" + quote(value, safe="/,:@") for key, value in pairs if value != "")
    return head + "?" + query if query else head


def transport_kind(params):
    kind = params.get("type", "").strip().lower()
    if kind in ("", "none", "raw", "tcp"):
        return "tcp"
    if kind == "splithttp":
        return "xhttp"
    return kind


def clean_extra(value):
    if not value:
        return ""
    try:
        data = json.loads(value)
    except ValueError:
        return ""
    if not isinstance(data, dict) or not data:
        return ""
    return json.dumps(normalize_ranges(data), ensure_ascii=False, separators=(",", ":"))


RANGE_FIELDS = {"scMaxEachPostBytes", "scMinPostsIntervalMs", "scStreamUpServerSecs", "xPaddingBytes", "maxConcurrency", "maxConnections", "cMaxReuseTimes", "hMaxRequestTimes", "hMaxReusableSecs"}


def normalize_ranges(data):
    result = {}
    for key, value in data.items():
        if isinstance(value, dict):
            result[key] = normalize_ranges(value)
        elif key in RANGE_FIELDS and isinstance(value, (int, float)) and not isinstance(value, bool):
            result[key] = str(int(value))
        elif key in RANGE_FIELDS and isinstance(value, str):
            result[key] = value.strip().lstrip("+")
        else:
            result[key] = value
    return result


def sanitize_vless_trojan(link, scheme):
    head, params = split_link(link)
    kind = transport_kind(params)
    security = params.get("security", "").strip().lower()
    if security == "":
        security = "tls" if scheme == "trojan" else "none"
    if security in ("false", "0", "no", "null", "off", "disabled"):
        security = "tls" if scheme == "trojan" else "none"
    sni_source = params.get("sni") or params.get("peer") or params.get("host") or ""
    sni = clean_host(sni_source) if security in ("tls", "reality") else ""
    pairs = []
    if scheme == "vless":
        pairs.append(("encryption", "none"))
        flow = params.get("flow", "").strip()
        if flow.endswith("-udp443"):
            flow = flow[:-7]
        if flow and flow != "none" and security in ("tls", "reality") and kind == "tcp":
            pairs.append(("flow", flow))
    pairs.append(("security", security))
    pairs.append(("type", kind))
    if security in ("tls", "reality"):
        pairs.append(("sni", sni))
        fingerprint = params.get("fp", "").strip().lower()
        if fingerprint not in VALID_FINGERPRINTS:
            fingerprint = "chrome" if security == "reality" else ""
        pairs.append(("fp", fingerprint))
        pairs.append(("alpn", params.get("alpn", "")))
        if is_true(params.get("allowInsecure", "")) or is_true(params.get("insecure", "")):
            pairs.append(("allowInsecure", "1"))
    if security == "reality":
        pairs.append(("pbk", params.get("pbk", "")))
        pairs.append(("sid", params.get("sid", "")))
    if kind in ("ws", "httpupgrade"):
        pairs.append(("path", params.get("path", "") or "/"))
        pairs.append(("host", params.get("host", "")))
    elif kind == "xhttp":
        pairs.append(("path", params.get("path", "") or "/"))
        pairs.append(("host", params.get("host", "")))
        pairs.append(("mode", params.get("mode", "")))
        pairs.append(("extra", clean_extra(params.get("extra", ""))))
    elif kind == "grpc":
        pairs.append(("serviceName", params.get("serviceName", "") or params.get("path", "")))
    return join_link(head, pairs)


def sanitize_hysteria2(link):
    head, params = split_link("hysteria2://" + link.split("://", 1)[1])
    pairs = [("sni", clean_host(params.get("sni", "")))]
    if is_true(params.get("insecure", "")) or is_true(params.get("allowInsecure", "")):
        pairs.append(("insecure", "1"))
    pairs.append(("alpn", params.get("alpn", "")))
    pairs.append(("pinSHA256", params.get("pinSHA256", "")))
    if params.get("obfs") == "salamander":
        pairs.append(("obfs", "salamander"))
        pairs.append(("obfs-password", params.get("obfs-password", "")))
    return join_link(head, pairs)


def sanitize_tuic(link):
    head, params = split_link(link)
    pairs = [("sni", clean_host(params.get("sni", "")))]
    pairs.append(("alpn", params.get("alpn", "")))
    pairs.append(("congestion_control", params.get("congestion_control") or params.get("congestion_controller") or "bbr"))
    pairs.append(("udp_relay_mode", params.get("udp_relay_mode", "")))
    if is_true(params.get("allow_insecure", "")) or is_true(params.get("insecure", "")):
        pairs.append(("allow_insecure", "1"))
    return join_link(head, pairs)


VMESS_SECURITY = {"auto", "none", "zero", "aes-128-gcm", "chacha20-poly1305", "aes-128-ctr"}


def sanitize_vmess(link):
    data = decode_vmess(link.split("://", 1)[1].split("#", 1)[0])
    security = str(data.get("scy") or "auto").strip().lower()
    data["scy"] = security if security in VMESS_SECURITY else "auto"
    tls = str(data.get("tls") or "").strip().lower()
    if tls in ("tls", "1", "true"):
        data["tls"] = "tls"
    elif tls in ("", "none", "0", "false"):
        data["tls"] = "none" if tls else ""
    else:
        raise ValueError("vmess tls mode " + tls)
    encoded = base64.b64encode(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).decode("ascii")
    return "vmess://" + encoded


def sanitize_ss(link):
    rest = link.split("://", 1)[1].split("#", 1)[0]
    main, _, query = rest.partition("?")
    if "plugin=" in query:
        raise ValueError("ss plugin")
    main = unquote(main).strip().rstrip("/")
    if "@" not in main:
        main = base64.b64decode(fix_b64(main)).decode("utf-8")
    userinfo, hostport = main.rsplit("@", 1)
    if ":" not in userinfo:
        userinfo = base64.b64decode(fix_b64(userinfo)).decode("utf-8")
    method, password = userinfo.split(":", 1)
    host, _, port = hostport.strip().rpartition(":")
    method = {"chacha20-poly1305": "chacha20-ietf-poly1305"}.get(method.strip(), method.strip())
    if not method or not password or not host or not 0 < int(port) < 65536:
        raise ValueError("ss incomplete")
    encoded = base64.urlsafe_b64encode((method + ":" + password).encode("utf-8")).decode("ascii").rstrip("=")
    return "ss://" + encoded + "@" + host.lower() + ":" + str(int(port))


def fix_b64(text):
    text = text.replace("-", "+").replace("_", "/")
    return text + "=" * (-len(text) % 4)


def sanitize_link(link):
    scheme = link.split("://", 1)[0].lower()
    if scheme == "hy2":
        scheme = "hysteria2"
    if scheme not in ALLOWED_SCHEMES:
        return None
    try:
        if scheme in ("vless", "trojan"):
            return sanitize_vless_trojan(link, scheme)
        if scheme == "hysteria2":
            return sanitize_hysteria2(link)
        if scheme == "tuic":
            return sanitize_tuic(link)
        if scheme == "vmess":
            return sanitize_vmess(link)
        if scheme == "ss":
            return sanitize_ss(link)
        return link.split("#", 1)[0]
    except Exception:
        return None
