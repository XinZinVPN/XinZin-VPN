import base64
import json
from urllib.parse import parse_qsl, unquote

from outbounds import fix_base64
from sanitize import is_true

QUALITY_ICONS = ["☁️", "🌧️", "🌩️", "⛈️"]
STRONG_CIPHERS = {"aes-128-gcm", "aes-192-gcm", "aes-256-gcm", "chacha20-ietf-poly1305", "chacha20-poly1305", "xchacha20-ietf-poly1305", "xchacha20-poly1305"}


def link_params(link):
    query = link.split("#", 1)[0].partition("?")[2]
    return dict(parse_qsl(query, keep_blank_values=True))


def shadowsocks_method(link):
    rest = link.split("://", 1)[1].split("#", 1)[0].split("?", 1)[0]
    if "@" in rest:
        userinfo = unquote(rest.rsplit("@", 1)[0])
    else:
        userinfo = base64.b64decode(fix_base64(unquote(rest))).decode("utf-8", errors="replace").rsplit("@", 1)[0]
    if ":" not in userinfo:
        userinfo = base64.b64decode(fix_base64(userinfo)).decode("utf-8", errors="replace")
    return userinfo.split(":", 1)[0].strip().lower()


def is_secure(link):
    scheme = link.split("://", 1)[0].lower()
    try:
        if scheme == "vmess":
            payload = link.split("://", 1)[1].split("#", 1)[0]
            data = json.loads(base64.b64decode(fix_base64(payload)).decode("utf-8", errors="replace"))
            if str(data.get("tls", "")).strip().lower() not in ("tls", "reality"):
                return False
            return not any(is_true(data.get(key, "")) for key in ("allowInsecure", "skip-cert-verify", "insecure"))
        params = link_params(link)
        if scheme in ("vless", "trojan"):
            security = params.get("security", "").strip().lower() or ("tls" if scheme == "trojan" else "none")
            if security not in ("tls", "reality"):
                return False
            return not (is_true(params.get("allowInsecure", "")) or is_true(params.get("insecure", "")))
        if scheme in ("hysteria2", "hy2"):
            return not (is_true(params.get("insecure", "")) or is_true(params.get("allowInsecure", "")))
        if scheme == "tuic":
            return not (is_true(params.get("allow_insecure", "")) or is_true(params.get("insecure", "")))
        if scheme == "ss":
            method = shadowsocks_method(link)
            return method in STRONG_CIPHERS or method.startswith("2022-blake3")
        return False
    except Exception:
        return False


def quality_tier(node, speed_limits, latency_limits):
    speed = node.get("speed", 0)
    latency = node.get("latency", 0)
    speed_tier = sum(1 for limit in speed_limits if speed >= limit)
    latency_tier = sum(1 for limit in latency_limits if 0 < latency <= limit)
    return (speed_tier + latency_tier) // 2


def quality_icon(node, speed_limits, latency_limits):
    return QUALITY_ICONS[quality_tier(node, speed_limits, latency_limits)]
