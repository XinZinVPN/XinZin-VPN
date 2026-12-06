import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from runner import BASE_PORT, ProxyBatch, make_batches
from log import crossed

PLAIN_CHECKS = [
    ("http://detectportal.firefox.com/success.txt", 200, b"success"),
    ("http://connectivitycheck.gstatic.com/generate_204", 204, b""),
]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch(port, url, timeout):
    proxy = "http://127.0.0.1:" + str(port)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy}), NoRedirect)
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept-Encoding": "identity", "Cache-Control": "no-cache"})
    with opener.open(request, timeout=timeout) as response:
        return response.status, response.read(20000)


def check_tamper(port, timeout):
    answered = 0
    tampered = False
    for url, expected_status, expected_body in PLAIN_CHECKS:
        try:
            status, body = fetch(port, url, timeout)
        except urllib.error.HTTPError as error:
            if 300 <= error.code < 400:
                answered += 1
                tampered = True
            continue
        except Exception:
            continue
        answered += 1
        if status != expected_status or body.strip() != expected_body:
            tampered = True
    if not answered:
        return None
    return tampered


def run_batch(batch, timeout):
    with ProxyBatch(batch) as proxies:
        if not proxies.ready:
            return [None for _ in batch]
        with ThreadPoolExecutor(max_workers=len(batch)) as pool:
            futures = [pool.submit(check_tamper, BASE_PORT + index, timeout) for index in range(len(batch))]
            return [future.result() for future in futures]


def check_tampering(pairs, batch_size, timeout, deadline=None):
    stats = Counter()
    batches = make_batches(pairs, batch_size)
    total = len(batches)
    for done, batch in enumerate(batches, 1):
        if deadline and time.time() > deadline:
            stats["not checked: out of time"] = sum(len(rest) for rest in batches[done - 1:])
            break
        for (node, _), result in zip(batch, run_batch(batch, timeout)):
            node["tamper"] = result
            node["tampered"] = result is True
            if result is None:
                stats["tamper: unknown"] += 1
            elif result:
                stats["tamper: modified traffic"] += 1
            else:
                stats["tamper: clean"] += 1
        if crossed(done - 1, done, total):
            print("  " + str(done * 100 // total) + "%", flush=True)
    return stats
