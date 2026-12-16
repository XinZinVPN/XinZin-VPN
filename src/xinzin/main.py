import base64
import urllib.request
from collections import Counter
from pathlib import Path

import yaml

from parsers import parse_link, parse_error, link_name, identity_key
from sanitize import ALLOWED_SCHEMES, sanitize_link
from ru_probe import probe_russia
from asn import filter_by_asn
from log import section, end_sections, note, write_summary

import time

from check_tcp import check_tcp
from outbounds import build_outbound, XrayOnly
from xray import build_xray_outbound, filter_valid_xray
from singbox import filter_valid
from check_url import check_url
from geo import detect_countries
from check_speed import check_speed
from tamper import check_tampering
from infocache import load_info, get_fresh, put, save_info

import sys

from render import render, build_header, render_raw, build_simple_header
from age import mark_new, save_ages
from quality import quality_icon, QUALITY_ICONS
from publish import count_published, validate, write_output

ROOT = Path(__file__).resolve().parents[2]


def download(url):
    request = urllib.request.Request(url, headers={"User-Agent": "XinZinVPN"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", errors="replace")


def decode_if_base64(text):
    if "://" in text:
        return text
    try:
        compact = "".join(text.split())
        compact += "=" * (-len(compact) % 4)
        return base64.b64decode(compact).decode("utf-8", errors="replace")
    except Exception:
        return text


def get_lines(text):
    lines = []
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            lines.append(line)
    return lines


def write_list(nodes, filename, title):
    lines = render_raw(nodes)
    if not lines:
        return 0
    write_output(build_simple_header(title, len(lines)) + lines, ROOT, filename)
    return len(lines)


def main():
    run_started = time.time()
    config = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
    sources = sorted(config["sources"], key=lambda source: source["priority"])
    unique = {}
    broken_samples = []
    unparsed_reasons = Counter()
    unsupported_protocols = Counter()
    section("XinZinVPN: parse and dedupe report")
    for source in sources:
        name = source["name"]
        try:
            text = decode_if_base64(download(source["url"]))
        except Exception as error:
            print(f"[FAIL] {name}: {error}")
            continue
        lines = get_lines(text)
        added = 0
        duplicates = 0
        broken = 0
        source_samples = []
        unsupported = 0
        for line in lines:
            node = parse_link(line)
            if node is None:
                broken += 1
                reason = parse_error(line)
                unparsed_reasons[reason] += 1
                if len(source_samples) < 3:
                    source_samples.append(line[:90] + "  <- " + reason)
                continue
            if node["protocol"] not in ALLOWED_SCHEMES:
                unsupported += 1
                unsupported_protocols[node["protocol"]] += 1
                continue
            clean = sanitize_link(line)
            if clean is None:
                broken += 1
                reason = parse_error(line)
                unparsed_reasons[reason] += 1
                if len(source_samples) < 3:
                    source_samples.append(line[:90] + "  <- " + reason)
                continue
            key = identity_key(clean)
            if key in unique:
                duplicates += 1
                unique[key]["sources"].add(name)
                if source.get("ru_tested"):
                    unique[key]["ru_tested"] = True
                continue
            node["link"] = clean
            node["ru_tested"] = bool(source.get("ru_tested"))
            node["name"] = link_name(line)
            node["source"] = name
            node["sources"] = {name}
            unique[key] = node
            added += 1
        print(f"[OK] {name} (priority {source['priority']}): {len(lines)} lines, new {added}, duplicates {duplicates}, unparsed {broken}, unsupported (http/socks etc.) {unsupported}")
        for sample in source_samples:
            print("    unparsed: " + sample)
    if unparsed_reasons:
        print(f"=== unparsed lines by reason: {dict(unparsed_reasons.most_common(10))} ===")
    protocols = Counter(node["protocol"] for node in unique.values())
    print(f"=== unique servers: {len(unique)} ===")
    note("Unique servers from sources", len(unique))
    note("Written XinZinVPN_RawServers.txt", write_list(list(unique.values()), "XinZinVPN_RawServers.txt", "XinZinVPN Raw"))
    print(f"=== by protocol: {dict(protocols)} ===")
    print(f"=== dropped unsupported protocols: {dict(unsupported_protocols)} ===")
    if broken_samples:
        print("=== examples of unparsed lines ===")
        for sample in broken_samples:
            print(sample)
    settings = yaml.safe_load((ROOT / "config" / "settings.yaml").read_text(encoding="utf-8"))
    started = time.time()
    alive, skipped = check_tcp(list(unique.values()), settings["tcp_timeout_seconds"], settings["tcp_parallel"])
    duration = round(time.time() - started)
    section("TCP check")
    print(f"checked: {len(unique) - len(skipped)}, alive: {len(alive)}, dead: {len(unique) - len(skipped) - len(alive)}, skipped (UDP protocols): {len(skipped)}")
    print(f"alive by protocol: {dict(Counter(node['protocol'] for node in alive))}")
    print(f"time: {duration} s")
    note("Alive by TCP", len(alive))
    alive_ids = {id(node) for node in alive + skipped}
    note("Written XinZinVPN_TCPServers.txt", write_list(alive + skipped, "XinZinVPN_TCPServers.txt", "XinZinVPN TCP"))
    built = []
    xray_built = []
    not_converted = Counter()
    for node in alive + skipped:
        tag = "NODE_" + str(len(built) + len(xray_built))
        try:
            outbound = build_outbound(node["link"], tag)
        except XrayOnly:
            if node["protocol"] != "vless":
                not_converted["xhttp is supported by clients only for vless: " + node["protocol"]] += 1
                continue
            try:
                xray_built.append((node, build_xray_outbound(node["link"], tag)))
            except Exception as error:
                not_converted["xray " + node["protocol"] + ": " + type(error).__name__ + " " + str(error)[:60]] += 1
            continue
        except Exception as error:
            not_converted[node["protocol"] + ": " + type(error).__name__ + " " + str(error)[:60]] += 1
            continue
        built.append((node, outbound))
    section("Outbound build")
    print(f"built for sing-box: {len(built)}, built for Xray (xhttp): {len(xray_built)}, not converted: {sum(not_converted.values())}")
    for reason, count in not_converted.most_common(15):
        print(f"  {count} x {reason}")
    started = time.time()
    good, bad = filter_valid([outbound for _, outbound in built])
    section("sing-box check")
    print(f"valid: {len(good)}, rejected: {len(bad)}, time: {round(time.time() - started)} s")
    note("Valid in sing-box", len(good))
    for message, count in Counter(message[:120] for _, message in bad).most_common(10):
        print(f"  {count} x {message}")
    node_by_tag = {outbound["tag"]: node for node, outbound in built}
    pairs = [(node_by_tag[outbound["tag"]], outbound) for outbound in good]
    started = time.time()
    xray_good, xray_bad = filter_valid_xray([outbound for _, outbound in xray_built])
    section("Xray check")
    print(f"valid: {len(xray_good)}, rejected: {len(xray_bad)}, time: {round(time.time() - started)} s")
    note("Valid in Xray (xhttp)", len(xray_good))
    for message, count in Counter(message[:120] for _, message in xray_bad).most_common(10):
        print(f"  {count} x {message}")
    xray_node_by_tag = {outbound["tag"]: node for node, outbound in xray_built}
    for outbound in xray_good:
        node = xray_node_by_tag[outbound["tag"]]
        node["engine"] = "xray"
        pairs.append((node, outbound))
    started = time.time()
    section("URL test")
    passed, reasons = check_url(pairs, settings["url_test_batch_size"], settings["url_test_timeout_seconds"], settings["url_test_retries"])
    print(f"tested: {len(pairs)}, passed: {len(passed)}, failed: {len(pairs) - len(passed)}, time: {round(time.time() - started)} s")
    print(f"passed by protocol: {dict(Counter(node['protocol'] for node in passed))}")
    print(f"Xray: tested {len(xray_good)}, passed {sum(1 for node in passed if node.get('engine') == 'xray')}")
    note("Passed URL test", len(passed))
    note("Passed URL test (Xray)", sum(1 for node in passed if node.get("engine") == "xray"))
    url_ids = {id(node) for node in passed}
    note("Written XinZinVPN_URLServers.txt", write_list(passed, "XinZinVPN_URLServers.txt", "XinZinVPN URL"))
    for reason, count in reasons.most_common(10):
        print(f"  {count} x {reason}")
    passed_ids = {id(node) for node in passed}
    passed_pairs = [(node, outbound) for node, outbound in pairs if id(node) in passed_ids]
    started = time.time()
    section("Speed test")
    tested = len(passed_pairs)
    passed_pairs, speed_reasons, speeds = check_speed(passed_pairs, settings["url_test_batch_size"], settings["speed_download_bytes"], settings["speed_timeout_seconds"], settings["speed_parallel"], settings["speed_min_mbps"])
    passed = [node for node, _ in passed_pairs]
    print(f"tested: {tested}, passed: {len(passed_pairs)}, time: {round(time.time() - started)} s")
    note("Passed speed test", len(passed_pairs))
    note("Passed speed test (Xray)", sum(1 for node in passed if node.get("engine") == "xray"))
    speed_ids = {id(node) for node in passed}
    print(f"downloads completed: {len(speeds)}, at least Mbit/s: {dict((limit, sum(1 for speed in speeds if speed >= limit)) for limit in (0.5, 1, 2, 5, 10, 20))}")
    for reason, count in speed_reasons.most_common(10):
        print(f"  {count} x {reason}")
    started = time.time()
    info_path = ROOT / "cache" / "node_info.json"
    info = load_info(info_path)
    section("Country detection")
    to_detect = []
    for node, outbound in passed_pairs:
        hit = get_fresh(info, node, "country", settings["cache_country_hours"])
        if hit:
            node["country"] = hit[0]
        else:
            to_detect.append((node, outbound))
    services_used = detect_countries(to_detect, settings["url_test_batch_size"], settings["geo_timeout_seconds"])
    for node, _ in to_detect:
        if node.get("country"):
            put(info, node, "country", [node["country"]])
    save_info(info_path, info)
    countries = Counter(node.get("country") or "unknown" for node in passed)
    print(f"time: {round(time.time() - started)} s, from cache: {len(passed_pairs) - len(to_detect)}, checked now: {len(to_detect)}")
    print(f"countries: {dict(countries.most_common(15))}")
    print(f"answered by: {dict(services_used)}")
    before = len(passed)
    passed = [node for node in passed if node.get("country") != "RU"]
    print(f"removed servers with exit in RU: {before - len(passed)}")
    note("After removing RU exit", len(passed))
    started = time.time()
    section("ASN filter")
    before = len(passed)
    passed, asn_stats = filter_by_asn(passed, settings, info=info)
    save_info(info_path, info)
    print(f"time: {round(time.time() - started)} s, removed: {before - len(passed)}")
    for reason, count in asn_stats.items():
        print(f"  {count} x {reason}")
    note("After ASN filter", len(passed))
    started = time.time()
    section("Russia probe")
    before = len(passed)
    time_left = settings["run_limit_seconds"] - (time.time() - run_started)
    probe_budget = max(0, min(settings["ru_probe_budget_seconds"], time_left - settings["run_reserve_seconds"]))
    probe_settings = dict(settings, ru_probe_budget_seconds=probe_budget, ru_probe_enabled=settings["ru_probe_enabled"] and probe_budget >= 60)
    print(f"time left: {round(time_left)} s, probe budget: {round(probe_budget)} s")
    passed, probe_stats = probe_russia(passed, ROOT / "cache" / "ru_probe.json", probe_settings)
    print(f"time: {round(time.time() - started)} s, removed: {before - len(passed)}")
    for reason, count in probe_stats.items():
        print(f"  {count} x {reason}")
    note("After Russia probe", len(passed))
    time_left = settings["run_limit_seconds"] - (time.time() - run_started)
    if settings.get("tamper_check_enabled") and time_left >= settings["tamper_min_seconds"]:
        started = time.time()
        section("Traffic tampering check")
        kept_ids = {id(node) for node in passed}
        final_pairs = [(node, outbound) for node, outbound in passed_pairs if id(node) in kept_ids]
        to_check = []
        for node, outbound in final_pairs:
            hit = get_fresh(info, node, "tamper", settings["cache_tamper_hours"])
            if hit:
                node["tampered"] = bool(hit[0])
            else:
                to_check.append((node, outbound))
        deadline = run_started + settings["run_limit_seconds"] - 120
        tamper_stats = check_tampering(to_check, settings["url_test_batch_size"], settings["tamper_timeout_seconds"], deadline)
        for node, _ in to_check:
            if node.get("tamper") is not None:
                put(info, node, "tamper", [bool(node["tamper"])])
        save_info(info_path, info)
        print(f"time: {round(time.time() - started)} s, from cache: {len(final_pairs) - len(to_check)}, checked now: {len(to_check)}")
        for reason, count in sorted(tamper_stats.items()):
            print(f"  {count} x {reason}")
        note("Traffic modified (🔓)", sum(1 for node in passed if node.get("tampered")))
    elif settings.get("tamper_check_enabled"):
        section("Traffic tampering check")
        print(f"skipped: only {round(time_left)} s left of the run limit")
        note("Tampering check", "skipped, not enough time")
    ages = mark_new(passed, ROOT / "cache" / "first_seen.json", settings["new_hours"], settings["age_grace_hours"])
    quality_counts = Counter(quality_icon(node, settings["quality_speed_mbps"], settings["quality_latency_seconds"]) for node in passed)
    section("Quality and age")
    print(f"quality: {dict((icon, quality_counts[icon]) for icon in QUALITY_ICONS)}, new: {sum(1 for node in passed if node['is_new'])}")
    note("Quality (" + "/".join(QUALITY_ICONS) + ")", "/".join(str(quality_counts[icon]) for icon in QUALITY_ICONS))
    note("New (🆕)", sum(1 for node in passed if node["is_new"]))
    lines = render(passed, settings)
    previous_count = count_published(settings["published_url"])
    ok, message = validate(lines)
    section("Publish")
    print(f"new: {len(lines)}, previous: {previous_count}")
    if not ok:
        print("REJECTED: " + message)
        note("Published", "rejected: " + message)
        end_sections()
        write_summary()
        sys.exit(1)
    write_output(build_header(passed, len(lines)) + lines, ROOT, "XinZinVPN_Servers.txt")
    save_ages(ROOT / "cache" / "first_seen.json", ages)
    print("written XinZinVPN_Servers.txt")
    note("Published", len(lines))
    section("Sources report")
    published_ids = {id(node) for node in passed}
    stages = {"listed": None, "alive": alive_ids, "url": url_ids, "speed": speed_ids, "published": published_ids}
    counts = {stage: Counter() for stage in stages}
    exclusive = Counter()
    for node in unique.values():
        for name in node["sources"]:
            for stage, ids in stages.items():
                if ids is None or id(node) in ids:
                    counts[stage][name] += 1
        if id(node) in published_ids and len(node["sources"]) == 1:
            exclusive[next(iter(node["sources"]))] += 1
    for name in sorted(counts["listed"], key=lambda item: (-counts["published"][item], item)):
        listed = counts["listed"][name]
        print(f"  {name}: listed {listed} > alive {counts['alive'][name]} > url {counts['url'][name]} > speed {counts['speed'][name]} > published {counts['published'][name]} ({round(counts['published'][name] * 100 / listed)}%), only here {exclusive[name]}")
    note("Run time (min)", round((time.time() - run_started) / 60, 1))
    end_sections()
    write_summary()
main()
