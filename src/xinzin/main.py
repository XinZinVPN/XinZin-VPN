import base64
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

import yaml

from parsers import parse_link, parse_error, link_name, identity_key
from sanitize import ALLOWED_SCHEMES, sanitize_link
from ru_proxies import limit_proxies, parse_proxies
from ru_probe import probe_russia
from asn import filter_by_asn
import log
from log import section, end_sections, note, write_summary

import time

from check_tcp import check_tcp, UDP_PROTOCOLS
from outbounds import build_outbound, XrayOnly
from xray import build_xray_outbound, filter_valid_xray
from singbox import filter_valid
from check_url import check_url
from runner import VantageDown
from stats import publish_stats
from rupool import load_pool, save_pool, pool_nodes, add_found, update_checked
from vantage import find_vantage, tcp_via_vantage, verify_chain_config
from geo import detect_countries, runner_country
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


def parse_nodes(text, source_name):
    nodes = []
    for line in get_lines(decode_if_base64(text)):
        node = parse_link(line)
        if node is None or node["protocol"] not in ALLOWED_SCHEMES:
            continue
        clean = sanitize_link(line)
        if clean is None:
            continue
        node["link"] = clean
        node["name"] = link_name(line)
        node["source"] = source_name
        nodes.append(node)
    return nodes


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
            log.error("sources", name + ": " + type(error).__name__ + " " + str(error)[:100])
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
    log.set_debug(settings.get("debug_servers"))
    settings["runner_country"] = runner_country(settings["geo_timeout_seconds"])
    print("GitHub runner country: " + settings["runner_country"])
    note("Runner country", settings["runner_country"])
    vantage = None
    pool_path = ROOT / "cache" / "ru_pool.json"
    ru_pool = load_pool(pool_path)
    section("Russian servers (test vantage)")
    if settings.get("ru_vantage_enabled"):
        started = time.time()
        try:
            ru_nodes = []
            code = settings["ru_vantage_country"]
            ru_urls = dict(settings["ru_vantage_sources"])
            for name, template in settings["ru_country_sources"].items():
                ru_urls[name] = template.replace("{CODE}", code.upper()).replace("{code}", code.lower())
            for ru_name, ru_url in ru_urls.items():
                try:
                    ru_text = download(ru_url)
                except urllib.error.HTTPError as error:
                    log.warn("Russian servers", ru_name + ": HTTP " + str(error.code) + " (" + ru_url + ")")
                    continue
                except Exception as error:
                    log.error("Russian servers", ru_name + ": " + type(error).__name__ + " " + str(error)[:100])
                    continue
                found = parse_nodes(ru_text, ru_name)
                print(f"downloaded {ru_name}: {len(found)} servers")
                ru_nodes += found
            ru_nodes = list({(node["address"], node["port"]): node for node in reversed(ru_nodes)}.values())
            proxy_groups = []
            for proxy_source in settings["ru_proxy_sources"]:
                try:
                    found = parse_proxies(download(proxy_source["url"]), proxy_source["name"], proxy_source["scheme"])
                except Exception as error:
                    log.warn("Russian proxies", proxy_source["name"] + ": " + type(error).__name__ + " " + str(error)[:100])
                    continue
                print(f"downloaded {proxy_source['name']}: {len(found)} proxies")
                proxy_groups.append(found)
            preferred = proxy_groups[:1]
            others = [node for group in proxy_groups[1:] for node in group]
            proxies = limit_proxies(preferred + [others], settings["ru_proxy_limit"])
            print(f"Russian proxies to test: {len(proxies)}")
            taken = {(node["address"], node["port"]) for node in ru_nodes}
            ru_nodes += [node for node in proxies if (node["address"], node["port"]) not in taken]
            saved_nodes = pool_nodes(ru_pool)
            print(f"saved Russian-exit servers from earlier runs: {len(saved_nodes)}")
            known = {(node["address"], node["port"]) for node in saved_nodes}
            ru_nodes = saved_nodes + [node for node in ru_nodes if (node["address"], node["port"]) not in known]
            print(f"Russian candidates in total: {len(ru_nodes)}")
            vantage, vantage_stats = find_vantage(ru_nodes, settings)
            for reason, count in vantage_stats.items():
                print(f"  {count} x {reason}")
            pool_stats = update_checked(ru_pool, saved_nodes, settings["ru_pool_max_fails"])
            confirmed = [node for node in ru_nodes if node.get("ru_exit") == "RU" and not node.get("unblocked") and node.get("ru_ok") and node["source"] != "RU-pool"]
            pool_stats["new from lists"] = add_found(ru_pool, confirmed)
            print("Russian pool: " + ", ".join(f"{count} {reason}" for reason, count in pool_stats.items()) + f"; in pool now: {len(ru_pool)}")
            save_pool(pool_path, ru_pool)
            note("Russian pool", len(ru_pool))
        except Exception:
            log.error_traceback("Russian servers")
        if vantage is None:
            print("no good Russian server found: all checks run from the GitHub runner (runner mode)")
            note("Test mode", "Runner (no good Russian server)")
        else:
            best = vantage.current()
            print(f"vantage: {vantage.name()}, {best['speed']} Mbit/s, {best['latency']} s; spare servers: {len(vantage.entries) - 1}")
            note("Test mode", "Russia (TCP and URL through " + vantage.name() + ")")
        print(f"time: {round(time.time() - started)} s")
    else:
        print("disabled in settings: all checks run from the GitHub runner (runner mode)")
        note("Test mode", "Runner (disabled in settings)")
    started = time.time()
    section("TCP check")
    alive, skipped = check_tcp(list(unique.values()), settings["tcp_timeout_seconds"], settings["tcp_parallel"])
    duration = round(time.time() - started)
    print(f"checked: {len(unique) - len(skipped)}, alive: {len(alive)}, dead: {len(unique) - len(skipped) - len(alive)}, skipped (UDP protocols): {len(skipped)}")
    print(f"alive by protocol: {dict(Counter(node['protocol'] for node in alive))}")
    print(f"time: {duration} s")
    note("Alive by TCP (from the runner)", len(alive))
    ru_alive_ids = None
    built = []
    xray_built = []
    not_converted = Counter()
    for node in alive + skipped:
        tag = "NODE_" + str(len(built) + len(xray_built))
        try:
            outbound = build_outbound(node["link"], tag)
        except XrayOnly as error:
            if node["protocol"] != "vless" and "http header" not in str(error):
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
    print(f"built for sing-box: {len(built)}, built for Xray (xhttp, tcp http header): {len(xray_built)}, not converted: {sum(not_converted.values())}")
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
    all_pairs = pairs
    if vantage is not None:
        ok, message = verify_chain_config(vantage, [outbound for _, outbound in pairs])
        if not ok:
            log.error("Russian servers", "sing-box rejected the chain config: " + message[:200])
            vantage = None
            note("Test mode", "Runner (chain config rejected by sing-box)")
    if vantage is not None:
        started = time.time()
        section("TCP check through the Russian server")
        try:
            ru_alive, _, ru_stats = tcp_via_vantage([node for node, _ in pairs], vantage, settings)
            ru_alive_ids = {id(node) for node in ru_alive}
            for reason, count in ru_stats.items():
                print(f"  {count} x {reason}")
            print(f"reachable from the runner but not from Russia: {sum(1 for node, _ in pairs if node['protocol'] not in UDP_PROTOCOLS and id(node) not in ru_alive_ids)}")
            print(f"time: {round(time.time() - started)} s")
            note("Alive by TCP (from Russia)", len(ru_alive_ids))
            pairs = [(node, outbound) for node, outbound in pairs if node["protocol"] in UDP_PROTOCOLS or id(node) in ru_alive_ids]
        except Exception as error:
            if not isinstance(error, VantageDown):
                log.error_traceback("TCP via Russian server")
            else:
                log.error("TCP via Russian server", str(error))
            print("falling back to runner mode")
            vantage = None
            ru_alive_ids = None
            note("Test mode", "Runner (the Russian server failed during the TCP check)")
    tcp_final = alive + skipped if ru_alive_ids is None else [node for node in alive if id(node) in ru_alive_ids] + skipped
    alive_ids = {id(node) for node in tcp_final}
    note("Written XinZinVPN_TCPServers.txt", write_list(tcp_final, "XinZinVPN_TCPServers.txt", "XinZinVPN TCP"))
    started = time.time()
    section("URL test")
    passed = None
    if vantage is not None:
        try:
            passed, reasons = check_url(pairs, settings["url_test_batch_size"], settings["url_test_timeout_seconds"], settings["url_test_retries"], vantage, settings["ru_vantage_url_timeout_seconds"], settings["ru_vantage_url_parallel"], "URL test through the Russian server", settings["ru_vantage_url_batch_size"])
            if len(passed) < settings["ru_vantage_min_pass"]:
                log.error("URL test", f"only {len(passed)} servers passed through the Russian server (minimum {settings['ru_vantage_min_pass']}): the result is not trusted")
                passed = None
        except Exception as error:
            if not isinstance(error, VantageDown):
                log.error_traceback("URL test through the Russian server")
            passed = None
        if passed is None:
            print("falling back to runner mode: URL test from the runner")
            vantage = None
            pairs = all_pairs
            ru_alive_ids = None
            alive_ids = {id(node) for node in alive + skipped}
            note("Test mode", "Runner (the Russian server result was not trusted)")
            started = time.time()
    if passed is None:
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
            node["country_split"] = bool(hit[1]) if len(hit) > 1 else False
        else:
            to_detect.append((node, outbound))
    services_used = detect_countries(to_detect, settings["url_test_batch_size"], settings["geo_timeout_seconds"])
    for node, _ in to_detect:
        if node.get("country"):
            put(info, node, "country", [node["country"], bool(node.get("country_split"))])
    save_info(info_path, info)
    countries = Counter(node.get("country") or "unknown" for node in passed)
    print(f"time: {round(time.time() - started)} s, from cache: {len(passed_pairs) - len(to_detect)}, checked now: {len(to_detect)}")
    print(f"countries: {dict(countries.most_common(15))}")
    print(f"answered by: {dict(services_used)}")
    before = len(passed)
    ru_exit_found = [node for node in passed if node.get("country") == "RU"]
    passed = [node for node in passed if node.get("country") != "RU"]
    print(f"removed servers with exit in RU: {before - len(passed)}")
    if ru_exit_found:
        print(f"saved to the Russian pool: {add_found(ru_pool, ru_exit_found)} new, {len(ru_pool)} in total")
        save_pool(pool_path, ru_pool)
    note("After removing RU exit", len(passed))
    if vantage is not None:
        section("ASN filter and Russia probe")
        print("skipped: TCP and URL checks were already made through a Russian server")
        note("ASN filter / Russia probe", "skipped (real test from Russia)")
    else:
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
    limit = settings["runner_max_servers"]
    if vantage is None and settings["runner_country"] != "RU" and len(passed) > limit:
        section("Server limit (test ran outside Russia)")
        before = len(passed)
        passed = sorted(passed, key=lambda node: (-node.get("speed", 0), node.get("latency") or 99))[:limit]
        print(f"removed the slowest: {before - len(passed)}, left: {len(passed)}")
        note("After server limit", len(passed))
    time_left = settings["run_limit_seconds"] - (time.time() - run_started)
    if settings.get("tamper_check_enabled"):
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
        deadline = max(run_started + settings["run_limit_seconds"] - 120, time.time() + settings["tamper_reserve_seconds"])
        tamper_stats = check_tampering(to_check, settings["url_test_batch_size"], settings["tamper_timeout_seconds"], deadline)
        for node, _ in to_check:
            node["tamper_unknown"] = node.get("tamper") is None
            if not node["tamper_unknown"]:
                put(info, node, "tamper", [bool(node["tamper"])])
        save_info(info_path, info)
        print(f"time: {round(time.time() - started)} s, from cache: {len(final_pairs) - len(to_check)}, checked now: {len(to_check)}")
        for reason, count in sorted(tamper_stats.items()):
            print(f"  {count} x {reason}")
        note("Traffic modified (⚠️)", sum(1 for node in passed if node.get("tampered")))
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
    section("README statistics")
    try:
        publish_stats(passed, settings, ROOT, run_started, {id(node): outbound for node, outbound in passed_pairs})
    except Exception:
        log.error_traceback("stats")
    note("Run time (min)", round((time.time() - run_started) / 60, 1))
    note("Runtime errors / warnings", str(len(log.errors)) + " / " + str(len(log.warnings)))
    if log.errors or log.warnings:
        section("Runtime errors and warnings")
        for kind, items in (("ERROR", log.errors), ("WARN", log.warnings)):
            for (stage, message), count in Counter((stage, message[:200]) for stage, message in items).most_common(40):
                print(f"{kind} x{count} {stage}: {message}")
    end_sections()
    write_summary()


try:
    main()
except SystemExit:
    raise
except BaseException:
    log.error_traceback("main")
    end_sections()
    write_summary()
    raise
