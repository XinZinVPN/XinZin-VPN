import time
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import log
from runner import BASE_PORT, ProxyBatch, engine_of, make_batches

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


def run_batch(batch, size, timeout, parallel, progress):
    with ProxyBatch(batch) as proxies:
        if not proxies.ready:
            for _ in batch:
                progress.tick(False)
            return [(0.0, proxies.name + " did not start")] * len(batch)

        def work(index):
            result = measure_download(BASE_PORT + index, size, timeout)
            progress.tick(not result[1])
            node = batch[index][0]
            log.debug("speed " + node["protocol"] + " " + node["address"] + ":" + str(node["port"]) + " [" + str(node.get("source")) + "] " + (str(result[0]) + " Mbit/s" if not result[1] else result[1]))
            return result

        with ThreadPoolExecutor(max_workers=parallel) as pool:
            return list(pool.map(work, range(len(batch))))


def check_speed(pairs, batch_size, size, timeout, parallel, min_mbps, label="Speed test"):
    passed = []
    reasons = Counter()
    speeds = []
    batches = make_batches(pairs, batch_size)
    progress = log.Progress(label, len(pairs), "server", "downloaded")
    for number, batch in enumerate(batches, 1):
        started = time.time()
        for (node, outbound), (mbps, reason) in zip(batch, run_batch(batch, size, timeout, parallel, progress)):
            node["speed"] = mbps
            if reason:
                reasons[("[xray] " if node.get("engine") == "xray" else "") + reason] += 1
                continue
            speeds.append(mbps)
            if mbps < min_mbps:
                reasons["below minimum"] += 1
                continue
            passed.append((node, outbound))
        print("  batch " + str(number) + "/" + str(len(batches)) + " (" + engine_of(batch[0][0]) + ", " + log.plural(len(batch), "server") + "): " + str(round(time.time() - started)) + " s, passed the minimum so far " + str(len(passed)), flush=True)
    progress.finish()
    return passed, reasons, speeds
