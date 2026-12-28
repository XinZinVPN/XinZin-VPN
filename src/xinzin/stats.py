import json
import re
import time
from collections import Counter
from datetime import datetime
from urllib.parse import quote

import log
from check_url import check_url
from geo import flag
from publish import write_output
from quality import QUALITY_ICONS, quality_tier
from render import MSK, build_name, build_simple_header, rename_link, security_icon

TIERS = {}
for _tier, _codes in (
    (1, "US DE NL GB FR CA SG JP CH SE FI AU PL ES IT"),
    (2, "NO DK AT BE IE CZ RO BG TR BR KR HK IN AE IL LV LT EE PT GR"),
    (3, "UA MD RS HR SI SK HU IS LU CY MT AL MK BA ME GE AM AZ KZ MX AR CL CO PE ZA EG TH VN MY ID PH TW NZ SA QA"),
    (4, "AD MC LI SM BY RU UZ KG TJ MN KH LA MM BD LK NP PK BH KW OM JO LB MA TN DZ NG KE GH CR PA UY EC VE BO PY GT BS JM DO TT"),
    (5, "CN IR IQ SY YE AF TM BT MV BN TL PG FJ CU HT HN SV NI BZ GY SR BB LC GD AG DM VC KN LY SD ET TZ UG RW SN CI CM AO ZM ZW MZ NA BW MU SC MG"),
    (6, "VA PS KP SS SO ER DJ CF TD NE ML BF MR GN GW SL LR TG BJ GM CV ST GQ GA CG CD BI MW LS SZ KM SB VU WS TO KI FM MH PW NR TV"),
):
    for _code in _codes.split():
        TIERS[_code] = _tier

STAGES = [
    ("download", "Скачивание подписок", "Downloading subscriptions", "دریافت اشتراک‌ها", "下载订阅", "Abonelikleri indirme"),
    ("parse", "Разбор и удаление дубликатов", "Parsing and deduplication", "پردازش و حذف تکراری‌ها", "解析与去重", "Ayrıştırma ve tekrarların kaldırılması"),
    ("vantage", "Поиск российских серверов", "Finding Russian servers", "یافتن سرورهای روسی", "寻找俄罗斯服务器", "Rus sunucuları bulma"),
    ("tcp", "TCP Ping серверов", "TCP Ping of servers", "TCP Ping سرورها", "服务器 TCP Ping", "Sunucuların TCP Ping'i"),
    ("config", "Проверка конфигураций", "Configuration check", "بررسی پیکربندی", "配置检查", "Yapılandırma kontrolü"),
    ("tcp_ru", "TCP Ping через российский сервер", "TCP Ping through the Russian server", "TCP Ping از طریق سرور روسی", "通过俄罗斯服务器的 TCP Ping", "Rus sunucu üzerinden TCP Ping"),
    ("url", "URL Test", "URL Test", "URL Test", "URL Test", "URL Test"),
    ("speed", "Speed Test", "Speed Test", "Speed Test", "Speed Test", "Speed Test"),
    ("country", "Определение страны", "Country detection", "تشخیص کشور", "国家识别", "Ülke tespiti"),
    ("probe", "Проверка с российских узлов", "Check from Russian nodes", "بررسی از گره‌های روسیه", "来自俄罗斯节点的检测", "Rusya düğümlerinden kontrol"),
    ("tamper", "Проверка подмены трафика", "Traffic tampering check", "بررسی دستکاری ترافیک", "流量篡改检测", "Trafik müdahalesi kontrolü"),
    ("publish", "Публикация", "Publishing", "انتشار", "发布", "Yayınlama"),
]
STAGE_INDEX = {"ru": 1, "en": 2, "fa": 3, "zh": 4, "tr": 5}
SECTION_STAGE = {
    "XinZinVPN: parse and dedupe report": "parse",
    "Russian servers (test vantage)": "vantage",
    "TCP check": "tcp",
    "Outbound build": "config",
    "sing-box check": "config",
    "Xray check": "config",
    "TCP check through the Russian server": "tcp_ru",
    "URL test": "url",
    "Speed test": "speed",
    "Country detection": "country",
    "ASN filter": "probe",
    "Russia probe": "probe",
    "ASN filter and Russia probe": "probe",
    "Traffic tampering check": "tamper",
    "Quality and age": "publish",
    "Publish": "publish",
    "Sources report": "publish",
    "README statistics": "publish",
}

WORDS = {
    "ru": dict(active="Активные серверы:", servers="Серверов", total="Всего", best="Лучший", rare="Редкий", subs="Подписки:", sub="Подписка", link="Ссылка", slowest="Больше всего времени заняли:", ping_us="Пинг с раннера", ping_ru="Пинг с РФ", ms="мс", mb="MB/s", addr="Адрес", prot="Защита", file="Файл", country="Страна", b_updated="Обновлено", b_took="Время работы", b_servers="Серверов", b_ru="Тест из России", ru_yes="был", ru_no="не был", sec="с", legend="⚡ доля серверов качества 🌩️ и ⛈️; 💎 доля серверов в редких странах (уровни 4–6 приблизительной шкалы распространённости локаций у VPN-провайдеров; шкала оценочная, ориентир — обзор AIMultiple 2026); 🌐 доля подписки среди всех серверов. Защита: 🔒 шифрование TLS или Reality; 🔓 шифрования нет; ⚠️ сервер подменяет трафик. Лучший сервер выбирается по скорости загрузки, затем по пингу; редкий — по уровню редкости страны. Пинг с РФ измеряется только если проверки шли через российский сервер.", b_ru_last='Последний тест из РФ', ru_never='Ещё не был', b_count='Обновлено раз', count_note='«Обновлено раз» считает только полные запуски начиная с 24.12.2026.'),
    "en": dict(active="Active servers:", servers="Servers", total="Total", best="Best", rare="Rarest", subs="Subscriptions:", sub="Subscription", link="Link", slowest="The most time was spent on:", ping_us="Ping from the runner", ping_ru="Ping from Russia", ms="ms", mb="MB/s", addr="Address", prot="Security", file="File", country="Country", b_updated="Updated", b_took="Run time", b_servers="Servers", b_ru="Tested from Russia", ru_yes="yes", ru_no="no", sec="s", legend="⚡ share of servers with quality 🌩️ and ⛈️; 💎 share of servers in rare countries (levels 4–6 of an approximate scale of how widespread locations are among VPN providers; the scale is an estimate, with the AIMultiple 2026 review as a reference); 🌐 share of the subscription among all servers. Security: 🔒 TLS or Reality encryption; 🔓 no encryption; ⚠️ the server tampers with traffic. The best server is chosen by download speed, then by ping; the rarest by how rare its country is. Ping from Russia is measured only when the checks went through a Russian server.", b_ru_last='Last test from Russia', ru_never='Not yet', b_count='Times updated', count_note='"Times updated" counts only complete runs, starting from 24.12.2026.'),
    "fa": dict(active="سرورهای فعال:", servers="سرور", total="مجموع", best="بهترین", rare="کمیاب‌ترین", subs="اشتراک‌ها:", sub="اشتراک", link="لینک", slowest="بیشترین زمان صرف شد روی:", ping_us="پینگ از رانر", ping_ru="پینگ از روسیه", ms="ms", mb="MB/s", addr="آدرس", prot="امنیت", file="فایل", country="کشور", b_updated="به‌روزرسانی", b_took="مدت اجرا", b_servers="سرور", b_ru="آزمایش از روسیه", ru_yes="انجام شد", ru_no="انجام نشد", sec="ثانیه", legend="⚡ سهم سرورهای با کیفیت 🌩️ و ⛈️؛ 💎 سهم سرورهای کشورهای کمیاب (سطح‌های ۴ تا ۶ یک مقیاس تقریبی از میزان رواج مکان‌ها نزد ارائه‌دهندگان VPN؛ مقیاس تخمینی است و مرجع آن بررسی AIMultiple 2026 است)؛ 🌐 سهم اشتراک از کل سرورها. امنیت: 🔒 رمزنگاری TLS یا Reality؛ 🔓 بدون رمزنگاری؛ ⚠️ سرور ترافیک را دستکاری می‌کند. بهترین سرور بر اساس سرعت دانلود و سپس پینگ و کمیاب‌ترین بر اساس کمیابی کشور انتخاب می‌شود. پینگ از روسیه فقط وقتی اندازه‌گیری می‌شود که بررسی‌ها از طریق سرور روسی انجام شده باشد.", b_ru_last='آخرین آزمایش از روسیه', ru_never='هنوز انجام نشده', b_count='دفعات به\u200cروزرسانی', count_note='«دفعات به\u200cروزرسانی» فقط اجراهای کامل را از 24.12.2026 می\u200cشمارد.'),
    "zh": dict(active="活跃服务器：", servers="服务器", total="总计", best="最佳", rare="最稀有", subs="订阅：", sub="订阅", link="链接", slowest="耗时最多的阶段：", ping_us="运行器延迟", ping_ru="俄罗斯延迟", ms="ms", mb="MB/s", addr="地址", prot="安全", file="文件", country="国家", b_updated="更新", b_took="运行时间", b_servers="服务器", b_ru="俄罗斯检测", ru_yes="已进行", ru_no="未进行", sec="秒", legend="⚡ 质量为 🌩️ 和 ⛈️ 的服务器占比；💎 位于稀有国家的服务器占比（近似的 VPN 提供商地点普及度量表的 4–6 级；该量表为估算，参考 AIMultiple 2026 评测）；🌐 该订阅在全部服务器中的占比。安全：🔒 TLS 或 Reality 加密；🔓 无加密；⚠️ 服务器篡改流量。最佳服务器按下载速度、再按延迟选出；最稀有服务器按国家稀有程度选出。仅当检测经由俄罗斯服务器进行时才会测量俄罗斯延迟。", b_ru_last='上次俄罗斯检测', ru_never='尚未进行', b_count='更新次数', count_note='“更新次数”仅统计自 24.12.2026 起完整完成的运行。'),
    "tr": dict(active="Aktif sunucular:", servers="Sunucu", total="Toplam", best="En iyi", rare="En nadir", subs="Abonelikler:", sub="Abonelik", link="Bağlantı", slowest="En çok zaman harcanan aşamalar:", ping_us="Runner'dan ping", ping_ru="Rusya'dan ping", ms="ms", mb="MB/s", addr="Adres", prot="Güvenlik", file="Dosya", country="Ülke", b_updated="Güncelleme", b_took="Süre", b_servers="Sunucu", b_ru="Rusya'dan test", ru_yes="yapıldı", ru_no="yapılmadı", sec="sn", legend="⚡ kalitesi 🌩️ ve ⛈️ olan sunucuların oranı; 💎 nadir ülkelerdeki sunucuların oranı (VPN sağlayıcılarında konumların yaygınlığına dair yaklaşık bir ölçeğin 4–6. seviyeleri; ölçek tahminidir, referans AIMultiple 2026 incelemesidir); 🌐 aboneliğin tüm sunucular içindeki payı. Güvenlik: 🔒 TLS veya Reality şifrelemesi; 🔓 şifreleme yok; ⚠️ sunucu trafiğe müdahale ediyor. En iyi sunucu indirme hızına, sonra pinge göre; en nadir sunucu ülkesinin nadirliğine göre seçilir. Rusya'dan ping yalnızca kontroller Rus sunucu üzerinden yapıldıysa ölçülür.", b_ru_last="Rusya'dan son test", ru_never='Henüz yapılmadı', b_count='Güncelleme sayısı', count_note='"Güncelleme sayısı" yalnızca 24.12.2026\'dan itibaren tamamlanan çalışmaları sayar.'),
}
OTHER = {"ru": "Другие", "en": "Other", "fa": "سایر", "zh": "其他", "tr": "Diğer"}


def plural_ru(number, forms):
    if 11 <= number % 100 <= 14:
        return forms[2]
    if number % 10 == 1:
        return forms[0]
    if 2 <= number % 10 <= 4:
        return forms[1]
    return forms[2]


def duration_text(seconds, code):
    total = int(seconds)
    hours, rest = divmod(total, 3600)
    mins, secs = divmod(rest, 60)
    if total < 60:
        return str(secs) + " " + WORDS[code]["sec"]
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


def tier_of(country):
    if country == "XX":
        return 1
    return TIERS.get(country, 3)


def project_of(node):
    return str(node.get("source", "")).split("_", 1)[0]


def badge(label, message, color):
    def escape(text):
        return quote(str(text).replace("-", "--").replace("_", "__").replace(" ", "_"), safe="_-")

    return "https://img.shields.io/badge/" + escape(label) + "-" + escape(message) + "-" + color


def ping_cell(value, words):
    return (str(round(value * 1000)) + " " + words["ms"]) if value else "???"


def stage_durations(started):
    now = time.time()
    marks = [("download", started)] + [(SECTION_STAGE.get(title, "publish"), moment) for title, moment in log.timeline]
    result = Counter()
    for index, (stage, moment) in enumerate(marks):
        end = marks[index + 1][1] if index + 1 < len(marks) else now
        result[stage] += max(end - moment, 0)
    return result


def collect(nodes, settings):
    total = len(nodes)
    by_country = {}
    for node in nodes:
        by_country.setdefault(node.get("country") or "XX", []).append(node)
    speed_limits = settings["quality_speed_mbps"]
    latency_limits = settings["quality_latency_seconds"]
    icons = ["🔒", "🔓", "⚠️"]

    def row(group):
        tiers = Counter(quality_tier(node, speed_limits, latency_limits) for node in group)
        security = Counter(security_icon(node) for node in group)
        return {"count": len(group), "security": [security[icon] for icon in icons], "tiers": [tiers[index] for index in range(len(QUALITY_ICONS))]}

    rows = {country: row(group) for country, group in by_country.items()}
    rare_min = settings["rare_min_tier"]
    rare_ids = {id(node) for country, group in by_country.items() if tier_of(country) >= rare_min for node in group}
    projects = {}
    for node in nodes:
        projects.setdefault(project_of(node), []).append(node)
    sub_rows = {}
    for name, group in projects.items():
        strong = sum(1 for node in group if quality_tier(node, speed_limits, latency_limits) >= 2)
        sub_rows[name] = {"count": len(group), "strong": strong, "rare": sum(1 for node in group if id(node) in rare_ids)}
    fast = [node for node in nodes if node.get("speed")]
    best = min(fast, key=lambda node: (-node["speed"], node.get("latency") or 99)) if fast else None

    def rarity_key(node):
        country = node.get("country") or "XX"
        return (-tier_of(country), bool(node.get("country_split")), len(by_country[country]), -(node.get("speed") or 0))

    rarest = min(nodes, key=rarity_key) if nodes else None
    return {"total": total, "all": row(nodes), "countries": rows, "projects": sub_rows, "best": best, "rarest": rarest, "ru_tested": sum(1 for node in nodes if node.get("chained"))}


def load_history(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {"count": int(data["count"]), "last_ru": str(data.get("last_ru") or "")}
    except FileNotFoundError:
        return {"count": 0, "last_ru": ""}


def next_history(history, ru_tested):
    last_ru = datetime.now(MSK).strftime("%H:%M %d.%m.%Y") if ru_tested else history["last_ru"]
    return {"count": history["count"] + 1, "last_ru": last_ru}


def render_block(data, code, settings, started, stages, history):
    words = WORDS[code]
    base = settings["published_url"].rsplit("/", 1)[0]
    total = data["total"]
    ordered = sorted(data["countries"].items(), key=lambda item: (-item[1]["count"], item[0]))
    limit = settings["readme_top_countries"] or len(ordered)
    now = datetime.now(MSK).strftime("%H:%M %d.%m.%Y")
    elapsed = time.time() - started
    ru_percent = percent(data["ru_tested"], total)
    ru_message = (words["ru_yes"] + " (" + ru_percent + ")") if data["ru_tested"] else words["ru_no"]
    actions = "https://github.com/XinZinVPN/XinZin-VPN/actions"
    lines = [
        "[![" + words["b_updated"] + "](" + badge(words["b_updated"], now + " MSK", "blue") + ")](" + actions + ") "
        + "![" + words["b_took"] + "](" + badge(words["b_took"], duration_text(elapsed, code), "lightgrey") + ") "
        + "![" + words["b_servers"] + "](" + badge(words["b_servers"], total, "brightgreen") + ") "
        + "![" + words["b_ru"] + "](" + badge(words["b_ru"], ru_message, "success" if data["ru_tested"] else "red") + ") "
        + "![" + words["b_ru_last"] + "](" + badge(words["b_ru_last"], history["last_ru"] + " MSK" if history["last_ru"] else words["ru_never"], "blue" if history["last_ru"] else "lightgrey") + ") "
        + "![" + words["b_count"] + "](" + badge(words["b_count"], history["count"], "blueviolet") + ")",
        "",
        "**" + words["active"] + "**",
        "",
    ]
    head = [words["country"], words["servers"], "🌐", "🔒", "🔓", "⚠️"] + QUALITY_ICONS
    lines.append("| " + " | ".join(head) + " |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")

    def table_row(label, info):
        count = info["count"]
        cells = [label, str(count), percent(count, total)] + [percent(value, count) for value in info["security"]] + [str(value) for value in info["tiers"]]
        return "| " + " | ".join(cells) + " |"

    lines.append(table_row("🌐 " + words["total"], data["all"]))
    for country, info in ordered[:limit]:
        lines.append(table_row('<img src="pics/Active.webp" width="14" height="14" alt="">&nbsp;' + flag(None if country == "XX" else country), info))
    rest = ordered[limit:]
    if rest:
        merged = {"count": sum(info["count"] for _, info in rest), "security": [sum(info["security"][index] for _, info in rest) for index in range(3)], "tiers": [sum(info["tiers"][index] for _, info in rest) for index in range(len(QUALITY_ICONS))]}
        lines.append(table_row("🌍 " + OTHER[code] + " (" + str(len(rest)) + ")", merged))
    lines += ["", "| | " + " | ".join([words["country"], words["mb"], words["addr"], words["prot"], words["ping_us"] + " (" + settings.get("runner_country", "??") + ")", words["ping_ru"], words["file"]]) + " |", "| --- | --- | ---: | --- | :---: | ---: | ---: | --- |"]
    for key, icon, node, file in (("best", "⚡", data["best"], "BestServer.txt"), ("rare", "💎", data["rarest"], "Rarest.txt")):
        if node is None:
            continue
        cells = [icon + " " + words[key], flag(node.get("country")), str(round(node["speed"] / 8, 2)), node["address"] + ":" + str(node["port"]), security_icon(node), ping_cell(node.get("latency_us"), words), ping_cell(node.get("latency_ru"), words), "[" + file + "](" + base + "/" + file + ")"]
        lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "**" + words["subs"] + "**", "", "| " + words["sub"] + " | " + words["link"] + " | ⚡ | 💎 | 🌐 |", "| --- | --- | ---: | ---: | ---: |"]
    for name, info in sorted(data["projects"].items(), key=lambda item: (-item[1]["count"], item[0])):
        link = settings["project_links"].get(name)
        lines.append("| " + name + " | " + (("[" + link.split("github.com/")[-1] + "](" + link + ")") if link else "-") + " | " + percent(info["strong"], info["count"]) + " | " + percent(info["rare"], info["count"]) + " | " + percent(info["count"], total) + " |")
    spent = sum(stages.values()) or 1
    lines += ["", words["slowest"], ""]
    for number, (stage, seconds) in enumerate(stages.most_common(5), 1):
        names = next(item for item in STAGES if item[0] == stage)
        lines.append(str(number) + ". " + names[STAGE_INDEX[code]] + ": " + duration_text(seconds, code) + " (" + percent(seconds, spent) + ")")
    lines += ["", "<sub>" + words["legend"] + " " + words["count_note"] + "</sub>"]
    return "\n".join(lines)


def update_readme(path, data, settings, started, history):
    text = path.read_text(encoding="utf-8")
    stages = stage_durations(started)
    for code in WORDS:
        pattern = re.compile(r"(<!-- XINZIN_STATS_" + code.upper() + r" -->)(.*?)(<!-- /XINZIN_STATS_" + code.upper() + r" -->)", re.S)
        if not pattern.search(text):
            log.warn("stats", "markers for " + code + " are missing in README.md")
            continue
        block = render_block(data, code, settings, started, stages, history)
        text = pattern.sub(lambda match: match.group(1) + "\n\n" + block + "\n\n" + match.group(3), text)
    path.write_text(text, encoding="utf-8")


def fill_us_ping(node, outbound):
    probe = dict(node)
    try:
        passed, _ = check_url([(probe, outbound)], 10, 10, 1, label="Ping from the GitHub runner")
    except Exception:
        log.error_traceback("stats ping")
        return
    if passed and probe.get("latency_us"):
        node["latency_us"] = probe["latency_us"]


def write_special(node, filename, title, root, settings):
    lines = build_simple_header(title, 1) + [rename_link(node["link"], build_name(node, settings))]
    write_output(lines, root, filename)


def publish_stats(nodes, settings, root, started, outbounds):
    if not nodes:
        return
    data = collect(nodes, settings)
    seen = set()
    for node in (data["best"], data["rarest"]):
        if node is not None and id(node) not in seen and not node.get("latency_us") and id(node) in outbounds:
            seen.add(id(node))
            fill_us_ping(node, outbounds[id(node)])
    write_special(data["best"] or data["rarest"], "BestServer.txt", "XinZinVPN Best", root, settings)
    write_special(data["rarest"], "Rarest.txt", "XinZinVPN Rarest", root, settings)
    history_path = root / "cache" / "run_stats.json"
    try:
        history = next_history(load_history(history_path), data["ru_tested"])
    except Exception:
        log.error_traceback("run counter")
        update_readme(root / "README.md", data, settings, started, {"count": "?", "last_ru": ""})
    else:
        update_readme(root / "README.md", data, settings, started, history)
        history_path.parent.mkdir(parents=True, exist_ok=True)
        history_path.write_text(json.dumps(history), encoding="utf-8")
    print("stats: best " + str(data["best"]["address"] if data["best"] else None) + ", rarest " + str(data["rarest"]["address"] if data["rarest"] else None) + ", countries " + str(len(data["countries"])) + ", tested from Russia " + str(data["ru_tested"]) + " of " + str(data["total"]))
