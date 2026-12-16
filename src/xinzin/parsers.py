import base64
import json
import re
from urllib.parse import parse_qsl, unquote, urlsplit

VMESS_ALPHABET = re.compile(r"[A-Za-z0-9+/_=-]*")


def fix_base64(text):
    text = text.replace("-", "+").replace("_", "/")
    return text + "=" * (-len(text) % 4)


def split_host_port(hostport):
    hostport = hostport.strip().strip("/")
    if hostport.startswith("["):
        host, _, port = hostport[1:].partition("]:")
    else:
        host, _, port = hostport.rpartition(":")
    return host, int(port)


def decode_vmess(payload):
    payload = VMESS_ALPHABET.match(unquote(payload).strip()).group(0).rstrip("=")
    if len(payload) % 4 == 1:
        payload = payload[:-1]
    text = base64.b64decode(fix_base64(payload)).decode("utf-8", errors="replace").strip()
    data, _ = json.JSONDecoder().raw_decode(text)
    if not isinstance(data, dict):
        raise ValueError("vmess payload is not an object")
    return data


def parse_vmess(link):
    payload = link.split("://", 1)[1].split("#", 1)[0]
    data = decode_vmess(payload)
    return str(data["add"]).strip(), int(data["port"])


def parse_shadowsocks(link):
    rest = link.split("://", 1)[1].split("#", 1)[0].split("?", 1)[0]
    if "@" in rest:
        return split_host_port(rest.rsplit("@", 1)[1])
    decoded = base64.b64decode(fix_base64(rest)).decode("utf-8", errors="replace")
    return split_host_port(decoded.rsplit("@", 1)[1])


def parse_link(link):
    scheme = link.split("://", 1)[0].lower()
    if scheme == "hy2":
        scheme = "hysteria2"
    try:
        if scheme == "vmess":
            host, port = parse_vmess(link)
        elif scheme == "ss":
            host, port = parse_shadowsocks(link)
        else:
            parts = urlsplit(link)
            host, port = parts.hostname, parts.port
        if not host or not port:
            return None
        return {"protocol": scheme, "address": host.lower(), "port": port, "link": link}
    except Exception:
        return None


def parse_error(link):
    if "://" not in link:
        return "no scheme"
    scheme = link.split("://", 1)[0].lower()
    try:
        if scheme == "vmess":
            host, port = parse_vmess(link)
        elif scheme == "ss":
            host, port = parse_shadowsocks(link)
        else:
            parts = urlsplit(link)
            host, port = parts.hostname, parts.port
        if not host or not port:
            return scheme + ": no host or port"
    except Exception as error:
        return scheme + ": " + type(error).__name__ + " " + str(error)[:60]
    return scheme + ": rejected by sanitizer"


def link_name(link):
    scheme = link.split("://", 1)[0].lower()
    try:
        if scheme == "vmess":
            name = decode_vmess(link.split("://", 1)[1].split("#", 1)[0]).get("ps")
            if name:
                return str(name).strip()
        fragment = link.split("#", 1)[1] if "#" in link else ""
        return unquote(fragment).strip()
    except Exception:
        return ""


def identity_key(link):
    scheme = link.split("://", 1)[0].lower()
    if scheme == "hy2":
        scheme = "hysteria2"
    body = link.split("://", 1)[1].split("#", 1)[0]
    if scheme == "vmess":
        data = decode_vmess(body)
        data.pop("ps", None)
        return scheme + "://" + json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    head, _, query = body.partition("?")
    pairs = sorted(parse_qsl(query, keep_blank_values=True))
    return scheme + "://" + head.lower() + "?" + "&".join(key + "=" + value for key, value in pairs)
