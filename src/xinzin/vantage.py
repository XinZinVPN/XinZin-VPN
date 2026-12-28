import socket
import ssl
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import log
from check_speed import check_speed
from check_tcp import UDP_PROTOCOLS, check_tcp
from check_url import check_url
from geo import decide, detect_countries, lookup_country
from outbounds import XrayOnly, build_outbound
from ru_proxies import PROXY_SCHEMES, build_proxy_outbound
from runner import BASE_PORT, CHAIN_TAG, ProxyBatch, VantageDown, build_singbox_run_config
from singbox import filter_valid, run_check


BLOCKED_SITES = ["https://www.youtube.com/", "https://discord.com/", "https://www.instagram.com/", "https://x.com/", "https://www.patreon.com/", "https://www.linkedin.com/"]
BLOCKED_SITES_LIMIT = 2
RUSSIAN_SITES = ["https://max.ru/", "https://yandex.com/", "https://vk.ru/", "https://www.gosuslugi.ru/"]
RUSSIAN_SITES_MIN = 3


def site_opens(port, url, timeout):
    proxy = "http://127.0.0.1:" + str(port)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept-Encoding": "identity"})
    deadline = time.time() + timeout
    try:
        with opener.open(request, timeout=timeout) as response:
            received = 0
            while received < 65536:
                chunk = response.read1(16384)
                if not chunk:
                    break
                received += len(chunk)
                if time.time() > deadline:
                    return False
        return True
    except urllib.error.HTTPError:
        return True
    except urllib.error.URLError as error:
        return url in RUSSIAN_SITES and isinstance(error.reason, ssl.SSLCertVerificationError)
    except Exception:
        return False


def opened_sites(pairs, timeout):
    sites = BLOCKED_SITES + RUSSIAN_SITES
    if not pairs:
        return []
    with ProxyBatch(pairs) as proxies:
        if not proxies.ready:
            return [None for _ in pairs]

        def work(index):
            with ThreadPoolExecutor(max_workers=len(sites)) as pool:
                results = list(pool.map(lambda url: site_opens(BASE_PORT + index, url, timeout), sites))
            return {url for url, ok in zip(sites, results) if ok}

        with ThreadPoolExecutor(max_workers=min(len(pairs), 20)) as pool:
            return list(pool.map(work, range(len(pairs))))


class Vantage:
    def __init__(self, entries, proxy_parallel):
        self.entries = entries
        self.proxy_parallel = proxy_parallel
        self.index = 0

    def limit(self, workers):
        return min(workers, self.proxy_parallel) if self.current()["node"]["protocol"] in PROXY_SCHEMES else workers

    def current(self):
        return self.entries[self.index]

    def name(self):
        node = self.current()["node"]
        return node["address"] + ":" + str(node["port"]) + " (" + node["protocol"] + ", " + str(node.get("source")) + ")"

    def outbound(self):
        outbound = dict(self.current()["outbound"])
        outbound["tag"] = CHAIN_TAG
        return outbound

    def adjust(self, latency):
        return max(round(latency - self.current()["latency"], 2), 0.05)

    def advance(self):
        self.index += 1
        return self.index < len(self.entries)


def exit_country(node, outbound, timeout):
    with ProxyBatch([(node, outbound)]) as proxies:
        if not proxies.ready:
            return None
        return decide(lookup_country(BASE_PORT, timeout)) or None


def reaches_any_port(pairs, settings):
    if not pairs:
        return []
    with ProxyBatch(pairs) as proxies:
        if not proxies.ready:
            return [False for _ in pairs]

        def work(index):
            return any(opens_port(BASE_PORT + index, "portquiz.net", port, settings["ru_vantage_tcp_timeout_seconds"]) for port in (8443, 2053))

        with ThreadPoolExecutor(max_workers=min(len(pairs), 50)) as pool:
            return list(pool.map(work, range(len(pairs))))


def opens_port(port, host, target_port, timeout):
    proxy = "http://127.0.0.1:" + str(port)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy}))
    try:
        with opener.open("http://" + host + ":" + str(target_port) + "/", timeout=timeout) as response:
            return b"Port" in response.read(4096)
    except Exception:
        return False


def find_vantage(nodes, settings):
    stats = Counter()
    usable = [node for node in nodes if node["protocol"] not in UDP_PROTOCOLS]
    stats["udp protocols (cannot carry a chain)"] = len(nodes) - len(usable)
    print("Russian list: " + str(len(nodes)) + " servers, usable as a chain: " + str(len(usable)), flush=True)
    if not usable:
        return None, stats
    alive, _ = check_tcp(usable, settings["tcp_timeout_seconds"], settings["tcp_parallel"], "Russian servers: TCP check")
    stats["alive by TCP"] = len(alive)
    built = []
    for index, node in enumerate(alive):
        try:
            build = build_proxy_outbound if node["protocol"] in PROXY_SCHEMES else build_outbound
            built.append((node, build(node["link"], "RUV_" + str(index))))
        except XrayOnly:
            stats["xhttp (cannot carry a chain)"] += 1
        except Exception as error:
            stats["not converted: " + type(error).__name__] += 1
            log.debug("russian server " + node["address"] + ":" + str(node["port"]) + " not converted: " + str(error)[:80])
    good, bad = filter_valid([outbound for _, outbound in built])
    for message, count in Counter(message[:100] for _, message in bad).most_common(5):
        stats["rejected by sing-box: " + message] = count
    by_tag = {outbound["tag"]: node for node, outbound in built}
    pairs = [(by_tag[outbound["tag"]], outbound) for outbound in good]
    stats["valid in sing-box"] = len(pairs)
    if not pairs:
        return None, stats
    passed, reasons = check_url(pairs, settings["url_test_batch_size"], settings["url_test_timeout_seconds"], settings["url_test_retries"], label="Russian servers: URL test")
    stats["passed URL test"] = len(passed)
    for reason, count in reasons.most_common(5):
        stats["url failed: " + reason] = count
    keep = {id(node) for node in passed}
    pairs = [pair for pair in pairs if id(pair[0]) in keep]
    if not pairs:
        return None, stats
    for node, _ in pairs:
        node["ru_ok"] = True
    pairs, speed_reasons, _ = check_speed(pairs, settings["url_test_batch_size"], settings["speed_download_bytes"], settings["speed_timeout_seconds"], settings["speed_parallel"], settings["ru_vantage_min_mbps"], label="Russian servers: speed test")
    keep = {id(node) for node, _ in pairs}
    for node in nodes:
        if id(node) not in keep:
            node["ru_ok"] = False
    stats["passed speed test"] = len(pairs)
    for reason, count in speed_reasons.most_common(5):
        stats["speed failed: " + reason] = count
    detect_countries(pairs, settings["url_test_batch_size"], settings["geo_timeout_seconds"])
    ranked = []
    russian = []
    for node, outbound in pairs:
        node["ru_exit"] = node.get("country") or ""
        if node["ru_exit"] != "RU":
            stats["exit IP is not confirmed as Russia"] += 1
            log.debug("russian server " + node["address"] + ":" + str(node["port"]) + " exit IP country " + (node["ru_exit"] or "not detected"))
            continue
        russian.append((node, outbound))
    for (node, outbound), opened in zip(russian, opened_sites(russian, settings["ru_vantage_url_timeout_seconds"])):
        server = node["address"] + ":" + str(node["port"])
        if opened is None:
            stats["sites check did not start"] += 1
            continue
        blocked = [url.split("/")[2] for url in BLOCKED_SITES if url in opened]
        if len(blocked) >= BLOCKED_SITES_LIMIT:
            node["unblocked"] = True
            stats["Russian exit, but bypasses blocking (rejected)"] += 1
            print("  rejected " + server + ": opens " + ", ".join(blocked), flush=True)
            continue
        missing = [url.split("/")[2] for url in RUSSIAN_SITES if url not in opened]
        if len(RUSSIAN_SITES) - len(missing) < RUSSIAN_SITES_MIN:
            node["ru_ok"] = False
            stats["Russian exit, but Russian sites do not open (rejected)"] += 1
            print("  rejected " + server + ": does not open " + ", ".join(missing), flush=True)
            continue
        if node["latency"] > settings["ru_vantage_max_latency_seconds"]:
            stats["Russian exit, but too slow to answer (latency)"] += 1
            continue
        ranked.append((node["speed"] / (node["latency"] + 0.5), node, outbound))
    plain = [(node, outbound) for _, node, outbound in ranked if node["protocol"] in PROXY_SCHEMES]
    closed = {id(node) for (node, _), ok in zip(plain, reaches_any_port(plain, settings)) if not ok}
    stats["proxy allows only common ports (rejected)"] = len(closed)
    ranked = [item for item in ranked if id(item[1]) not in closed]
    ranked.sort(key=lambda item: -item[0])
    print("Servers with a confirmed Russian exit IP: " + str(len(ranked)), flush=True)
    for score, node, outbound in ranked[:10]:
        print("  " + node["address"] + ":" + str(node["port"]) + " " + node["protocol"] + " [" + str(node.get("source")) + "] " + str(node["speed"]) + " Mbit/s, " + str(node["latency"]) + " s, score " + str(round(score, 2)), flush=True)
    entries = [{"node": node, "outbound": outbound, "speed": node["speed"], "latency": node["latency"], "score": score} for score, node, outbound in ranked[:settings["ru_vantage_candidates"]]]
    if not entries:
        return None, stats
    return Vantage(entries, settings["ru_proxy_vantage_parallel"]), stats


def read_exact(sock, size):
    data = b""
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            break
        data += chunk
    return data


def socks_connect(port, host, target_port, timeout, settle):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            sock.sendall(b"\x05\x01\x00")
            if sock.recv(2) != b"\x05\x00":
                return False, "socks handshake"
            try:
                head = b"\x01" + socket.inet_pton(socket.AF_INET, host)
            except OSError:
                try:
                    head = b"\x04" + socket.inet_pton(socket.AF_INET6, host)
                except OSError:
                    name = host.encode("ascii", errors="ignore")
                    if not name or len(name) > 255:
                        return False, "bad address"
                    head = b"\x03" + bytes([len(name)]) + name
            sock.sendall(b"\x05\x01\x00" + head + target_port.to_bytes(2, "big"))
            reply = read_exact(sock, 4)
            if len(reply) < 4:
                return False, "no reply"
            if reply[1] != 0:
                return False, "socks reply " + str(reply[1])
            if reply[3] == 3:
                read_exact(sock, read_exact(sock, 1)[0] + 2)
            else:
                read_exact(sock, (4 if reply[3] == 1 else 16) + 2)
            sock.settimeout(settle)
            try:
                data = sock.recv(1)
            except socket.timeout:
                return True, "open"
            if data:
                return True, "open, server spoke first"
            return False, "closed by the Russian server"
    except ConnectionResetError:
        return False, "reset by the Russian server"
    except Exception as error:
        return False, type(error).__name__


def tcp_via_vantage(nodes, vantage, settings):
    to_check = [node for node in nodes if node["protocol"] not in UDP_PROTOCOLS]
    skipped = [node for node in nodes if node["protocol"] in UDP_PROTOCOLS]
    endpoints = list(dict.fromkeys((node["address"], node["port"]) for node in to_check))
    stats = Counter()
    while True:
        started = time.time()
        deadline = started + settings["ru_vantage_tcp_budget_seconds"]
        with ProxyBatch([], vantage) as proxies:
            if not proxies.ready or not proxies.control_ok():
                log.error("TCP via Russian server", "the server does not work as a vantage: " + vantage.name())
                if not vantage.advance():
                    raise VantageDown("no working Russian server left for the TCP check")
                continue
            progress = log.Progress("TCP check via Russian server " + vantage.name(), len(endpoints), "server", "alive")

            def work(endpoint):
                if time.time() > deadline:
                    progress.tick(True)
                    return None
                ok, reason = socks_connect(proxies.control_port, endpoint[0], endpoint[1], settings["ru_vantage_tcp_timeout_seconds"], settings["ru_vantage_tcp_settle_seconds"])
                progress.tick(ok)
                log.debug("tcp via ru " + endpoint[0] + ":" + str(endpoint[1]) + " " + ("alive" if ok else reason))
                return ok

            with ThreadPoolExecutor(max_workers=vantage.limit(settings["ru_vantage_tcp_parallel"])) as pool:
                results = dict(zip(endpoints, pool.map(work, endpoints)))
            progress.finish()
            healthy = proxies.control_ok()
        tested = [value for value in results.values() if value is not None]
        alive_count = sum(1 for value in tested if value)
        ratio = alive_count / len(tested) if tested else 0
        if not healthy or ratio < settings["ru_vantage_min_tcp_ratio"]:
            log.error("TCP via Russian server", "result is not trusted (alive " + str(alive_count) + " of " + str(len(tested)) + ", control " + ("ok" if healthy else "failed") + "): " + vantage.name())
            if not vantage.advance():
                raise VantageDown("no Russian server gave a trusted TCP result")
            continue
        break
    stats["endpoints tested"] = len(tested)
    stats["alive from Russia"] = alive_count
    stats["dead from Russia"] = len(tested) - alive_count
    stats["not tested (time budget)"] = len(results) - len(tested)
    alive = [node for node in to_check if results[(node["address"], node["port"])] is not False]
    return alive, skipped, stats


def verify_chain_config(vantage, outbounds):
    sample = [outbound for outbound in outbounds if outbound.get("type") not in ("hysteria", "hysteria2", "tuic")][:3]
    if not sample:
        return True, ""
    return run_check(build_singbox_run_config(sample, vantage))
