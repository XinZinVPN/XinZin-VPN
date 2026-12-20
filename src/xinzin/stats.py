import re
import time
from collections import Counter

import log
from geo import flag
from publish import write_output
from quality import QUALITY_ICONS, quality_tier
from render import MSK, build_name, build_simple_header, is_safe, rename_link
from datetime import datetime

PROVIDERS = {}
for _count, _codes in (
    (30, "BE CA DE IE JP NL NO RO SG ES CH GB US"),
    (29, "AU CZ DK FI FR IT SE"),
    (28, "AT BR BG MX NZ PL"),
    (27, "HK AR"),
    (25, "ZA MY CL"),
    (24, "TR CO KR TW ID TH"),
    (23, "IL PH UA"),
    (22, "PE"),
    (21, "IN"),
    (20, "AE VN NG"),
    (12, "PK"),
    (11, "BS KZ"),
    (10, "KE"),
    (9, "RU SA"),
    (8, "QA GH CN"),
    (6, "BY"),
    (4, "AO"),
    (3, "ET"),
    (1, "AG BJ BW BF CV FJ GM GY LR MG MW LC SC SL SR ZM CM CD ER GA GN XK PS RW SS SD SY TG TM UG ZW IR MH"),
):
    for _code in _codes.split():
        PROVIDERS[_code] = _count

WORDS = {
    "ru": dict(active="Активные серверы:", country="Страна", servers="Серверов", total="Всего", other="Другие", best="Лучший", rare="Редкий", subs="Подписки:", sub="Подписка", link="Ссылка", updated="Последнее обновление", took="Времени заняло", ping_us="Пинг {} мс с США", ping_ru="Пинг {} мс с РФ", addr="Адрес", legend="⚡ доля серверов качества 🌩️ и ⛈️; 💎 доля серверов в редких странах (их предлагают не более 9 из 30 VPN-провайдеров по данным AIMultiple, 2026); 🌐 доля подписки среди всех серверов. Лучший сервер выбирается по скорости загрузки, затем по пингу; редкий по числу VPN-провайдеров, которые предлагают его страну."),
    "en": dict(active="Active servers:", country="Country", servers="Servers", total="Total", other="Other", best="Best", rare="Rarest", subs="Subscriptions:", sub="Subscription", link="Link", updated="Last update", took="Run time", ping_us="Ping {} ms from the US", ping_ru="Ping {} ms from Russia", addr="Address", legend="⚡ share of servers with quality 🌩️ and ⛈️; 💎 share of servers in rare countries (offered by no more than 9 of 30 VPN providers according to AIMultiple, 2026); 🌐 share of the subscription among all servers. The best server is chosen by download speed, then by ping; the rarest by how few VPN providers offer its country."),
    "fa": dict(active="سرورهای فعال:", country="کشور", servers="سرور", total="مجموع", other="سایر", best="بهترین", rare="کمیاب‌ترین", subs="اشتراک‌ها:", sub="اشتراک", link="لینک", updated="آخرین به‌روزرسانی", took="مدت اجرا", ping_us="پینگ {} میلی‌ثانیه از آمریکا", ping_ru="پینگ {} میلی‌ثانیه از روسیه", addr="آدرس", legend="⚡ سهم سرورهای با کیفیت 🌩️ و ⛈️؛ 💎 سهم سرورهای کشورهای کمیاب (طبق AIMultiple در ۲۰۲۶ حداکثر ۹ از ۳۰ ارائه‌دهنده VPN آن‌ها را ارائه می‌کنند)؛ 🌐 سهم اشتراک از کل سرورها. بهترین سرور بر اساس سرعت دانلود و سپس پینگ و کمیاب‌ترین بر اساس تعداد کمتر ارائه‌دهندگان کشور آن انتخاب می‌شود."),
    "zh": dict(active="活跃服务器：", country="国家", servers="服务器", total="总计", other="其他", best="最佳", rare="最稀有", subs="订阅：", sub="订阅", link="链接", updated="最近更新", took="运行时间", ping_us="从美国延迟 {} 毫秒", ping_ru="从俄罗斯延迟 {} 毫秒", addr="地址", legend="⚡ 质量为 🌩️ 和 ⛈️ 的服务器占比；💎 位于稀有国家的服务器占比（据 AIMultiple 2026 年数据，30 家 VPN 提供商中最多 9 家提供该国家）；🌐 该订阅在全部服务器中的占比。最佳服务器按下载速度、再按延迟选出；最稀有服务器按提供其国家的 VPN 提供商数量最少选出。"),
    "tr": dict(active="Aktif sunucular:", country="Ülke", servers="Sunucu", total="Toplam", other="Diğer", best="En iyi", rare="En nadir", subs="Abonelikler:", sub="Abonelik", link="Bağlantı", updated="Son güncelleme", took="Çalışma süresi", ping_us="ABD'den {} ms ping", ping_ru="Rusya'dan {} ms ping", addr="Adres", legend="⚡ kalitesi 🌩️ ve ⛈️ olan sunucuların oranı; 💎 nadir ülkelerdeki sunucuların oranı (AIMultiple 2026 verilerine göre 30 VPN sağlayıcısından en fazla 9'u sunuyor); 🌐 aboneliğin tüm sunucular içindeki payı. En iyi sunucu indirme hızına, sonra pinge göre; en nadir sunucu ülkesini en az VPN sağlayıcısının sunmasına göre seçilir."),
}


def plural_ru(number, forms):
    if 11 <= number % 100 <= 14:
        return forms[2]
    if number % 10 == 1:
        return forms[0]
    if 2 <= number % 10 <= 4:
        return forms[1]
    return forms[2]


def duration_text(minutes, code):
    hours, mins = divmod(int(minutes), 60)
    if code == "ru":
        parts = []
        if hours:
            parts.append(str(hours) + " " + plural_ru(hours, ("час", "часа", "часов")))
        parts.append(str(mins) + " " + plural_ru(mins, ("минута", "минуты", "минут")))
        return " ".join(parts)
    units = {"en": ("h", "min"), "fa": ("ساعت", "دقیقه"), "zh": ("小时", "分钟"), "tr": ("sa", "dk")}[code]
    return ((str(hours) + " " + units[0] + " ") if hours else "") + str(mins) + " " + units[1]


def percent(part, whole):
    if not whole or not part:
        return "0%"
    value = part * 100 / whole
    return (str(round(value)) if value >= 1 else str(round(value, 2))) + "%"


def providers_for(country, share):
    if country == "XX":
        return 30
    known = PROVIDERS.get(country)
    if known is not None:
        return known
    return 25 if share >= 0.01 else 15 if share >= 0.002 else 6


def project_of(node):
    return str(node.get("source", "")).split("_", 1)[0]


def ping_text(node, words):
    us = node.get("latency_us")
    ru = node.get("latency_ru")
    return words["ping_us"].format(str(round(us * 1000)) if us else "???") + " | " + words["ping_ru"].format(str(round(ru * 1000)) if ru else "???")


def collect(nodes, settings):
    total = len(nodes)
    by_country = {}
    for node in nodes:
        by_country.setdefault(node.get("country") or "XX", []).append(node)
    speed_limits = settings["quality_speed_mbps"]
    latency_limits = settings["quality_latency_seconds"]

    def row(group):
        tiers = Counter(quality_tier(node, speed_limits, latency_limits) for node in group)
        safe = sum(1 for node in group if is_safe(node))
        return {"count": len(group), "safe": safe, "unsafe": len(group) - safe, "tiers": [tiers[index] for index in range(len(QUALITY_ICONS))]}

    rows = {country: row(group) for country, group in by_country.items()}
    shares = {country: len(group) / total for country, group in by_country.items()}
    rare_max = settings["rare_max_providers"]
    rare_ids = {id(node) for country, group in by_country.items() if providers_for(country, shares[country]) <= rare_max for node in group}
    projects = {}
    for node in nodes:
        projects.setdefault(project_of(node), []).append(node)
    sub_rows = {}
    for name, group in projects.items():
        strong = sum(1 for node in group if quality_tier(node, speed_limits, latency_limits) >= 2)
        sub_rows[name] = {"count": len(group), "strong": strong, "rare": sum(1 for node in group if id(node) in rare_ids)}
    fast = [node for node in nodes if node.get("speed")]
    best = min(fast, key=lambda node: (-node["speed"], node.get("latency") or 99)) if fast else None
    rarest = min(nodes, key=lambda node: (providers_for(node.get("country") or "XX", shares[node.get("country") or "XX"]), len(by_country[node.get("country") or "XX"]), -(node.get("speed") or 0))) if nodes else None
    return {"total": total, "all": row(nodes), "countries": rows, "projects": sub_rows, "best": best, "rarest": rarest}


def render_block(data, code, settings, started):
    words = WORDS[code]
    base = settings["published_url"].rsplit("/", 1)[0]
    total = data["total"]
    top = settings["readme_top_countries"]
    ordered = sorted(data["countries"].items(), key=lambda item: (-item[1]["count"], item[0]))
    lines = ["**" + words["active"] + "**", ""]
    head = ["", words["servers"], "🌐", "🔒", "🔓"] + QUALITY_ICONS
    lines.append("| " + " | ".join(head) + " |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")

    def table_row(label, info):
        cells = [label, str(info["count"]), percent(info["count"], total), percent(info["safe"], info["count"]), percent(info["unsafe"], info["count"])] + [str(value) for value in info["tiers"]]
        return "| " + " | ".join(cells) + " |"

    lines.append(table_row("🌐 " + words["total"], data["all"]))
    for country, info in ordered[:top]:
        lines.append(table_row(flag(None if country == "XX" else country), info))
    rest = ordered[top:]
    if rest:
        merged = {"count": sum(info["count"] for _, info in rest), "safe": sum(info["safe"] for _, info in rest), "unsafe": sum(info["unsafe"] for _, info in rest), "tiers": [sum(info["tiers"][index] for _, info in rest) for index in range(len(QUALITY_ICONS))]}
        lines.append(table_row("🌍 " + words["other"] + " (" + str(len(rest)) + ")", merged))
    for key, icon, node, file in (("best", "⚡", data["best"], "BestServer.txt"), ("rare", "💎", data["rarest"], "Rarest.txt")):
        if node is None:
            continue
        mbps = round(node["speed"] / 8, 2)
        lines += ["", icon + " **" + words[key] + ":** " + flag(node.get("country")) + " " + str(mbps) + " MB/s | " + words["addr"] + ": " + node["address"] + ":" + str(node["port"]) + " | " + ping_text(node, words) + " | [" + file + "](" + base + "/" + file + ")"]
    lines += ["", "**" + words["subs"] + "**", "", "| " + words["sub"] + " | " + words["link"] + " | ⚡ | 💎 | 🌐 |", "| --- | --- | ---: | ---: | ---: |"]
    for name, info in sorted(data["projects"].items(), key=lambda item: (-item[1]["count"], item[0])):
        link = settings["project_links"].get(name)
        lines.append("| " + name + " | " + (("[" + link.split("github.com/")[-1] + "](" + link + ")") if link else "-") + " | " + percent(info["strong"], info["count"]) + " | " + percent(info["rare"], info["count"]) + " | " + percent(info["count"], total) + " |")
    now = datetime.now(MSK).strftime("%H:%M %d/%m/%Y")
    lines += ["", "<sub>" + words["legend"] + "</sub>", "", words["updated"] + ": " + now + " MSK", "", words["took"] + ": " + duration_text((time.time() - started) / 60, code)]
    return "\n".join(lines)


def update_readme(path, data, settings, started):
    text = path.read_text(encoding="utf-8")
    for code in WORDS:
        pattern = re.compile(r"(<!-- XINZIN_STATS_" + code.upper() + r" -->)(.*?)(<!-- /XINZIN_STATS_" + code.upper() + r" -->)", re.S)
        if not pattern.search(text):
            log.warn("stats", "markers for " + code + " are missing in README.md")
            continue
        block = render_block(data, code, settings, started)
        text = pattern.sub(lambda match: match.group(1) + "\n\n" + block + "\n\n" + match.group(3), text)
    path.write_text(text, encoding="utf-8")


def write_special(node, filename, title, root, settings):
    lines = build_simple_header(title, 1) + [rename_link(node["link"], build_name(node, settings))]
    write_output(lines, root, filename)


def publish_stats(nodes, settings, root, started):
    if not nodes:
        return
    data = collect(nodes, settings)
    write_special(data["best"] or data["rarest"], "BestServer.txt", "XinZinVPN Best", root, settings)
    write_special(data["rarest"], "Rarest.txt", "XinZinVPN Rarest", root, settings)
    update_readme(root / "README.md", data, settings, started)
    print("stats: best " + str(data["best"]["address"] if data["best"] else None) + ", rarest " + str(data["rarest"]["address"] if data["rarest"] else None) + ", countries " + str(len(data["countries"])))
