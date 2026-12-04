import base64
import json
from urllib.parse import parse_qsl

from outbounds import fix_base64
from sanitize import is_true

QUALITY_ICONS = ["☁️", "🌧️", "🌩️", "⛈️"]


def link_params(link):
    query = link.split("#", 1)[0].partition("?")[2]
    return dict(parse_qsl(query, keep_blank_values=True))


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
        return scheme == "ss"
    except Exception:
        return False


def quality_icon(node, speed_limits, latency_limits):
    speed = node.get("speed", 0)
    latency = node.get("latency", 0)
    speed_tier = sum(1 for limit in speed_limits if speed >= limit)
    latency_tier = sum(1 for limit in latency_limits if 0 < latency <= limit)
    return QUALITY_ICONS[(speed_tier + latency_tier) // 2]
