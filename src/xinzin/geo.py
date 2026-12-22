import json
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from runner import BASE_PORT, ProxyBatch, make_batches
import log

AGREE = 2


def parse_trace(text):
    for line in text.splitlines():
        if line.startswith("loc="):
            return line[4:].strip()
    return None


def parse_json(key):
    return lambda text: json.loads(text).get(key)


SERVICES = [
    ("cloudflare", "https://www.cloudflare.com/cdn-cgi/trace", parse_trace),
    ("ip-api.com", "http://ip-api.com/json/?fields=status,countryCode", parse_json("countryCode")),
    ("ipwho.is", "https://ipwho.is/", parse_json("country_code")),
    ("ipinfo.io", "https://ipinfo.io/json", parse_json("country")),
    ("ipapi.co", "https://ipapi.co/json/", parse_json("country_code")),
]


def flag(code):
    if not code or len(code) != 2 or not code.isalpha():
        return "🇽🇽"
    return "".join(chr(0x1F1E6 + ord(letter) - 65) for letter in code.upper())


def fetch_text(opener, url, timeout):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with opener.open(request, timeout=timeout) as response:
        return response.read(20000).decode("utf-8", errors="replace")


def lookup_country(port, timeout):
    proxy = "http://127.0.0.1:" + str(port)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    answers = {}
    for name, url, extract in SERVICES:
        try:
            code = extract(fetch_text(opener, url, timeout))
        except Exception:
            continue
        if isinstance(code, str) and len(code) == 2 and code.isalpha():
            answers[name] = code.upper()
        if answers and Counter(answers.values()).most_common(1)[0][1] >= AGREE:
            break
    return answers


def runner_country(timeout):
    opener = urllib.request.build_opener()
    answers = {}
    for name, url, extract in SERVICES:
        try:
            code = extract(fetch_text(opener, url, timeout))
        except Exception:
            continue
        if isinstance(code, str) and len(code) == 2 and code.isalpha():
            answers[name] = code.upper()
        if answers and Counter(answers.values()).most_common(1)[0][1] >= AGREE:
            break
    return Counter(answers.values()).most_common(1)[0][0] if answers else "??"


def decide(answers):
    if not answers:
        return ""
    code, count = Counter(answers.values()).most_common(1)[0]
    if code == "RU" and count < AGREE:
        return ""
    return code


def run_batch(batch, timeout, progress):
    with ProxyBatch(batch) as proxies:
        if not proxies.ready:
            for _ in batch:
                progress.tick(False)
            return [{} for _ in batch]

        def work(index):
            node = batch[index][0]
            server = node["address"] + ":" + str(node["port"])
            try:
                answers = lookup_country(BASE_PORT + index, timeout)
            except Exception as error:
                log.runtime_error("Country detection", "exception", server + " " + type(error).__name__ + " " + str(error)[:100])
                answers = {}
            progress.tick(bool(decide(answers)))
            if len(set(answers.values())) > 1:
                log.runtime_error("Country detection", "country conflict", server + " " + str(answers) + " => " + (decide(answers) or "unknown"))
            elif not answers:
                log.runtime_error("Country detection", "no service answered", server)
            log.debug("country " + server + " " + str(answers))
            return answers

        with ThreadPoolExecutor(max_workers=len(batch)) as pool:
            return list(pool.map(work, range(len(batch))))


def classify(answers):
    if not answers:
        return "no answers"
    if len(set(answers.values())) > 1:
        return "sources disagree"
    if len(answers) == 1:
        return "one source only"
    return "sources agree"


def detect_countries(pairs, batch_size, timeout):
    stats = Counter()
    batches = make_batches(pairs, batch_size)
    progress = log.Progress("Country detection", len(pairs), "server", "country found")
    for batch in batches:
        for (node, _), answers in zip(batch, run_batch(batch, timeout, progress)):
            node["country"] = decide(answers)
            kind = classify(answers)
            node["country_split"] = kind == "sources disagree"
            stats[kind] += 1
    progress.finish()
    return stats
