import base64
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import log
from geo import flag
from outbounds import fix_base64
from quality import is_secure, quality_icon, quality_tier


MSK = timezone(timedelta(hours=3))


def moscow_time():
    return datetime.now(MSK).strftime("%H:%M %d/%m/%Y")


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


def security_icon(node):
    if node.get("tampered"):
        return "⚠️"
    return "🔒" if is_secure(node["link"]) else "🔓"


def name_icon(node):
    return "❓" if node.get("tamper_unknown") else security_icon(node)


def tested_from(node, settings):
    return "RU" if node.get("chained") else settings.get("runner_country", "??")


def build_name(node, settings):
    quality = quality_icon(node, settings["quality_speed_mbps"], settings["quality_latency_seconds"])
    age = "🆕" if node.get("is_new") else "🕰️"
    return "|".join([flag(node.get("country")), quality, age, name_icon(node), tested_from(node, settings)]) + " XinZinVPN"


def sort_key(node, settings):
    country = node.get("country")
    tier = quality_tier(node, settings["quality_speed_mbps"], settings["quality_latency_seconds"])
    return (country is None, country or "", -tier, not node.get("is_new"), not is_safe(node), -node.get("speed", 0))


def render(nodes, settings):
    lines = []
    for node in sorted(nodes, key=lambda item: sort_key(item, settings)):
        try:
            lines.append(rename_link(node["link"], build_name(node, settings)))
        except Exception as error:
            log.error("render", "server " + node["address"] + ":" + str(node["port"]) + " [" + str(node.get("source")) + "] dropped: " + type(error).__name__ + " " + str(error)[:80])
    return lines


def source_label(node):
    name = node.get("name")
    return node["source"] + " | " + name if name else node["source"]


def render_raw(nodes):
    lines = []
    for node in nodes:
        try:
            lines.append(rename_link(node["link"], source_label(node)))
        except Exception as error:
            log.error("render raw", "server " + node["address"] + ":" + str(node["port"]) + " dropped: " + type(error).__name__ + " " + str(error)[:80])
    return lines


def build_simple_header(title, total):
    updated = moscow_time()
    return [
        "#profile-title: " + title,
        "#profile-update-interval: 1",
        "#support-url: https://github.com/XinZinVPN/XinZin-VPN",
        "#profile-web-page-url: https://github.com/XinZinVPN/XinZin-VPN",
        "#announce: " + str(total) + " servers · updated " + updated + " MSK",
    ]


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
    updated = moscow_time()
    announce = fit_announce(str(total) + " servers · " + str(len(counts)) + " countries", ranked, " · updated " + updated + " MSK", 200)
    return [
        "#profile-title: 🌐XinZinVPN🌐",
        "#profile-update-interval: 1",
        "#support-url: https://github.com/XinZinVPN/XinZin-VPN",
        "#profile-web-page-url: https://github.com/XinZinVPN/XinZin-VPN",
        "#announce: " + announce,
    ]
