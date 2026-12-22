import json
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote
import log

API = "https://check-host.net"
UDP_PROTOCOLS = {"hysteria", "hysteria2", "tuic"}
CONTROL_HOST = "ya.ru"
CONTROL_PORT = 443


class ProbeUnavailable(Exception):
    pass


class ProbeRateLimited(ProbeUnavailable):
    pass


def api_get(path, timeout=20):
    request = urllib.request.Request(API + path, headers={"Accept": "application/json", "User-Agent": "XinZinVPN"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        if error.code == 429:
            raise ProbeRateLimited("HTTP 429")
        raise ProbeUnavailable("HTTP " + str(error.code))
    except Exception as error:
        raise ProbeUnavailable(type(error).__name__)


def get_russian_nodes(limit):
    data = api_get("/nodes/hosts")
    nodes = data.get("nodes", data)
    result = []
    for name, info in nodes.items():
        if not isinstance(info, dict):
            continue
        location = info.get("location") or [""]
        if str(location[0]).lower() == "ru":
            result.append(name)
    return sorted(result)[:limit]


def flatten(value):
    if isinstance(value, dict):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from flatten(item)


def probe_host(address, port, nodes, wait_seconds):
    path = "/check-tcp?host=" + quote(address + ":" + str(port)) + "".join("&node=" + name for name in nodes)
    data = api_get(path)
    request_id = data.get("request_id")
    if not request_id:
        raise ProbeUnavailable("no request id")
    deadline = time.time() + wait_seconds
    result = {}
    while time.time() < deadline:
        time.sleep(2)
        result = api_get("/check-result/" + request_id)
        if result and all(value is not None for value in result.values()):
            break
    answered = 0
    reachable = 0
    for value in result.values():
        entries = list(flatten(value))
        if not entries:
            continue
        answered += 1
        if any("time" in entry and "error" not in entry for entry in entries):
            reachable += 1
    return answered, reachable


def load_cache(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except Exception as error:
        log.error("Russia probe", "cannot read " + path.name + ": " + type(error).__name__ + " " + str(error)[:100])
        return {}


def save_cache(path, cache, now, keep_seconds):
    fresh = {key: value for key, value in cache.items() if now - value["ts"] < keep_seconds}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(fresh, sort_keys=True, separators=(",", ":")), encoding="utf-8")


def probe_russia(nodes, cache_path, settings):
    stats = Counter()
    if not settings.get("ru_probe_enabled"):
        return nodes, stats
    now = time.time()
    ttl = settings["ru_probe_ttl_hours"] * 3600
    cache = load_cache(cache_path)
    targets = [node for node in nodes if node["protocol"] not in UDP_PROTOCOLS and not node.get("ru_tested")]
    stats["udp or trusted, not probed"] = len(nodes) - len(targets)
    target_ids = {id(node) for node in targets}
    pending = [node for node in targets if now - cache.get(node["address"] + ":" + str(node["port"]), {"ts": 0})["ts"] >= ttl]
    pending = list({node["address"] + ":" + str(node["port"]): node for node in pending}.values())
    pending.sort(key=lambda node: cache.get(node["address"] + ":" + str(node["port"]), {"ts": 0})["ts"])
    try:
        russian_nodes = get_russian_nodes(settings["ru_probe_nodes"])
        if len(russian_nodes) < 2:
            raise ProbeUnavailable("fewer than 2 Russian probe nodes")
        answered, reachable = probe_host(CONTROL_HOST, CONTROL_PORT, russian_nodes, settings["ru_probe_wait_seconds"])
        if reachable == 0:
            raise ProbeUnavailable("control host unreachable from probe nodes")
    except ProbeUnavailable as error:
        stats["probe unavailable: " + str(error)] = 1
        log.error("Russia probe", "check-host.net is unavailable: " + str(error))
        pending = []
        russian_nodes = []
    deadline = now + settings["ru_probe_budget_seconds"]
    failures_in_row = 0
    parallel = settings["ru_probe_parallel"]
    progress = log.Progress("Russia probe", len(pending), "server", "probed")

    limited = threading.Event()

    def work(node):
        if limited.is_set():
            raise ProbeRateLimited("HTTP 429")
        try:
            return probe_host(node["address"], node["port"], russian_nodes, settings["ru_probe_wait_seconds"])
        except ProbeRateLimited:
            limited.set()
            raise

    for start in range(0, len(pending), parallel * 4):
        if time.time() > deadline or failures_in_row >= 8:
            stats["not probed in this run"] = len(pending) - start
            log.warn("Russia probe", "stopped early: " + ("time budget used" if time.time() > deadline else "8 errors in a row") + ", " + str(len(pending) - start) + " servers not probed")
            break
        chunk = pending[start:start + parallel * 4]
        with ThreadPoolExecutor(max_workers=parallel) as pool:
            futures = [pool.submit(work, node) for node in chunk]
            for node, future in zip(chunk, futures):
                key = node["address"] + ":" + str(node["port"])
                try:
                    answered, reachable = future.result()
                except ProbeRateLimited:
                    stats["skipped: HTTP 429"] += 1
                    continue
                except ProbeUnavailable as error:
                    failures_in_row += 1
                    stats["probe error"] += 1
                    log.error("Russia probe", "request for " + key + " failed: " + str(error))
                    progress.tick(False)
                    continue
                failures_in_row = 0
                if answered < 2:
                    stats["too few answers"] += 1
                    progress.tick(False)
                    log.debug("ru probe " + key + " too few answers (" + str(answered) + ")")
                    continue
                cache[key] = {"ok": reachable > 0, "ts": time.time()}
                stats["probed now"] += 1
                progress.tick(True)
                log.debug("ru probe " + key + " answered " + str(answered) + ", reachable " + str(reachable))
        if limited.is_set():
            stats["skipped: HTTP 429"] += max(len(pending) - start - len(chunk), 0)
            log.warn("Russia probe", "check-host.net answered HTTP 429: the probe is switched off until the next run")
            break
    progress.finish()
    kept = []
    for node in nodes:
        entry = cache.get(node["address"] + ":" + str(node["port"]))
        if entry is not None and not entry["ok"] and id(node) in target_ids:
            stats["removed: unreachable from Russian nodes"] += 1
            continue
        kept.append(node)
    save_cache(cache_path, cache, time.time(), ttl * 6)
    return kept, stats
