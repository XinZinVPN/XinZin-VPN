import base64
import json
from collections import Counter
from datetime import datetime, timezone
from urllib.parse import quote

from ads import AD_ICONS, AD_RANK
from geo import flag
from outbounds import fix_base64
from quality import is_secure, quality_icon, quality_tier


def clean_link(link):
    base = link.split("#", 1)[0]
    if base.lower().startswith("hy2://"):
        base = "hysteria2://" + base[6:]
    head, mark, query = base.partition("?")
    if not mark:
        return base
    parts = [part for part in query.split("&") if part]
    return head + "?" + "&".join(parts) if parts else head


def rename_link(link, name):
    scheme = link.split("://", 1)[0].lower()
    if scheme == "vmess":
        payload = link.split("://", 1)[1].split("#", 1)[0]
        data = json.loads(base64.b64decode(fix_base64(payload)).decode("utf-8", errors="replace"))
        data = {key: value for key, value in data.items() if value is not None and key not in ("name", "test_name")}
        data["v"] = "2"
        data["ps"] = name
        encoded = base64.b64encode(json.dumps(data, ensure_ascii=False).encode("utf-8")).decode("ascii")
        return "vmess://" + encoded
    return clean_link(link) + "#" + quote(name)


def is_safe(node):
    return is_secure(node["link"]) and not node.get("tampered")


def build_name(node, settings):
    quality = quality_icon(node, settings["quality_speed_mbps"], settings["quality_latency_seconds"])
    age = "🆕" if node.get("is_new") else "⌛"
    security = "🔒" if is_safe(node) else "🔓"
    parts = [flag(node.get("country")), quality, age, security]
    parts.append(AD_ICONS.get(node.get("ads"), AD_ICONS[None]))
    return "|".join(parts) + " XinZinVPN"


def sort_key(node, settings):
    country = node.get("country")
    tier = quality_tier(node, settings["quality_speed_mbps"], settings["quality_latency_seconds"])
    return (country is None, country or "", -tier, not node.get("is_new"), not is_safe(node), AD_RANK[node.get("ads")], -node.get("speed", 0))


def render(nodes, settings):
    lines = []
    for node in sorted(nodes, key=lambda item: sort_key(item, settings)):
        try:
            lines.append(rename_link(node["link"], build_name(node, settings)))
        except Exception:
            continue
    return lines


def fit_announce(head, ranked, tail, limit):
    best = head + tail
    for size in range(1, len(ranked) + 1):
        rest = len(ranked) - size
        text = head + " · " + " ".join(flag(country) + str(count) for country, count in ranked[:size]) + (" +" + str(rest) if rest else "") + tail
        if len(text.encode("utf-16-le")) // 2 > limit:
            break
        best = text
    return best


def build_header(nodes, total):
    counts = Counter(node["country"] for node in nodes if node.get("country"))
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    updated = datetime.now(timezone.utc).strftime("%H:%M %d/%m/%Y")
    announce = fit_announce(str(total) + " servers · " + str(len(counts)) + " countries", ranked, " · updated " + updated + " UTC", 200)
    return [
        "#profile-title: 🌐XinZinVPN🌐",
        "#profile-update-interval: 1",
        "#support-url: https://github.com/XinZinVPN/XinZin-VPN",
        "#profile-web-page-url: https://github.com/XinZinVPN/XinZin-VPN",
        "#announce: " + announce,
    ]
