import random
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import log
from runner import BASE_PORT, ProxyBatch, VantageDown, engine_of, make_batches

TEST_URL = "https://www.wikipedia.org/"
MIN_BYTES = 10000


def fetch_once(port, timeout):
    proxy = "http://127.0.0.1:" + str(port)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    url = TEST_URL + "?xz=" + str(random.randint(1, 10**9))
    headers = {"User-Agent": "Mozilla/5.0", "Cache-Control": "no-cache", "Accept-Encoding": "identity"}
    request = urllib.request.Request(url, headers=headers)
    limit = time.time() + timeout
    body = b""
    with opener.open(request, timeout=timeout) as response:
        status = response.status
        while True:
            chunk = response.read(16384)
            if not chunk:
                break
            body += chunk
            if time.time() > limit:
                return "slow"
    if status != 200:
        return "http " + str(status)
    if len(body) < MIN_BYTES or b"Wikipedia" not in body:
        return "bad content"
    return ""


def test_node(port, timeout, retries):
    reason = ""
    for _ in range(retries + 1):
        started = time.time()
        try:
            reason = fetch_once(port, timeout)
        except urllib.error.HTTPError as error:
            reason = "http " + str(error.code)
        except urllib.error.URLError as error:
            reason = "URLError " + str(error.reason)[:50]
        except Exception as error:
            reason = type(error).__name__
        if not reason:
            return True, "", round(time.time() - started, 2)
    return False, reason, 0


def run_batch(batch, timeout, retries, progress, chain=None, chain_timeout=None, chain_parallel=None):
    with ProxyBatch(batch, chain) as proxies:
        if not proxies.ready:
            for _ in batch:
                progress.tick(False)
            return [(node, False, proxies.name + " did not start", 0, False) for node, _ in batch]
        if proxies.chain is not None and not proxies.control_ok():
            raise VantageDown("control request through the Russian server failed before the batch")
        limit = chain_timeout or timeout if proxies.chain is not None else timeout
        workers = min(len(batch), chain_parallel or len(batch)) if proxies.chain is not None else len(batch)

        def work(index):
            ok, reason, latency = test_node(BASE_PORT + index, limit, retries)
            progress.tick(ok)
            node = batch[index][0]
            log.debug("url " + node["protocol"] + " " + node["address"] + ":" + str(node["port"]) + " [" + str(node.get("source")) + "]" + (" chained" if proxies.chained[index] else "") + " " + ("ok " + str(latency) + " s" if ok else reason))
            return ok, reason, latency

        if proxies.chain is not None:
            workers = proxies.chain.limit(workers)

        with ThreadPoolExecutor(max_workers=workers) as pool:
            outcomes = list(pool.map(work, range(len(batch))))
        results = [(node, ok, reason, latency, proxies.chained[index]) for index, ((node, _), (ok, reason, latency)) in enumerate(zip(batch, outcomes))]
        if proxies.chain is not None and len(batch) >= 20 and not any(result[1] for result in results) and not proxies.control_ok():
            raise VantageDown("the Russian server stopped answering during the batch")
        return results


def check_url(pairs, batch_size, timeout, retries, chain=None, chain_timeout=None, chain_parallel=None, label="URL test", chain_batch_size=None):
    passed = []
    reasons = Counter()
    batches = make_batches(pairs, chain_batch_size if chain is not None and chain_batch_size else batch_size)
    progress = log.Progress(label, len(pairs), "server", "passed")
    for number, batch in enumerate(batches, 1):
        started = time.time()
        snapshot = progress.snapshot()
        while True:
            try:
                results = run_batch(batch, timeout, retries, progress, chain, chain_timeout, chain_parallel)
                break
            except VantageDown as error:
                progress.restore(snapshot)
                log.error(label, str(error) + " (Russian server: " + chain.name() + ")")
                if not chain.advance():
                    raise
                print("  switching to the next Russian server: " + chain.name(), flush=True)
        for node, ok, reason, latency, chained in results:
            if ok:
                node["latency"] = chain.adjust(latency) if chained else latency
                node["latency_ru" if chained else "latency_us"] = node["latency"]
                node["chained"] = chained
                passed.append(node)
            else:
                reasons[("[xray] " if node.get("engine") == "xray" else "") + reason] += 1
        print("  batch " + str(number) + "/" + str(len(batches)) + " (" + engine_of(batch[0][0]) + ", " + log.plural(len(batch), "server") + "): " + str(round(time.time() - started)) + " s, passed so far " + str(len(passed)), flush=True)
    progress.finish()
    return passed, reasons
