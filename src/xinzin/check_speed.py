import time
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from runner import BASE_PORT, ProxyBatch, make_batches
from log import crossed

SPEED_URL = "https://speed.cloudflare.com/__down?bytes="


def measure_download(port, size, timeout):
    proxy = "http://127.0.0.1:" + str(port)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    headers = {"User-Agent": "Mozilla/5.0", "Accept-Encoding": "identity"}
    request = urllib.request.Request(SPEED_URL + str(size), headers=headers)
    started = time.time()
    received = 0
    try:
        with opener.open(request, timeout=timeout) as response:
            while True:
                chunk = response.read(65536)
                if not chunk:
                    break
                received += len(chunk)
                if time.time() - started > timeout:
                    return 0.0, "slow"
    except Exception as error:
        return 0.0, type(error).__name__
    elapsed = max(time.time() - started, 0.001)
    if received < size:
        return 0.0, "short"
    return round(size * 8 / 1000000 / elapsed, 2), ""


def run_batch(batch, size, timeout, parallel):
    with ProxyBatch(batch) as proxies:
        if not proxies.ready:
            return [(0.0, proxies.name + " did not start")] * len(batch)
        with ThreadPoolExecutor(max_workers=parallel) as pool:
            futures = [pool.submit(measure_download, BASE_PORT + index, size, timeout) for index in range(len(batch))]
            return [future.result() for future in futures]


def check_speed(pairs, batch_size, size, timeout, parallel, min_mbps):
    passed = []
    reasons = Counter()
    speeds = []
    batches = make_batches(pairs, batch_size)
    total = len(batches)
    for done, batch in enumerate(batches, 1):
        for (node, outbound), (mbps, reason) in zip(batch, run_batch(batch, size, timeout, parallel)):
            node["speed"] = mbps
            if reason:
                reasons[("[xray] " if node.get("engine") == "xray" else "") + reason] += 1
                continue
            speeds.append(mbps)
            if mbps < min_mbps:
                reasons["below minimum"] += 1
                continue
            passed.append((node, outbound))
        if crossed(done - 1, done, total):
            print("  " + str(done * 100 // total) + "%: passed so far " + str(len(passed)), flush=True)
    return passed, reasons, speeds
