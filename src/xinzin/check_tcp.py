import socket
from concurrent.futures import ThreadPoolExecutor

import log

UDP_PROTOCOLS = {"hysteria", "hysteria2", "tuic"}


def check_one(node, timeout):
    try:
        with socket.create_connection((node["address"], node["port"]), timeout=timeout):
            return True
    except Exception:
        return False


def check_tcp(nodes, timeout, parallel, label="TCP check"):
    to_check = [node for node in nodes if node["protocol"] not in UDP_PROTOCOLS]
    skipped = [node for node in nodes if node["protocol"] in UDP_PROTOCOLS]
    endpoints = list(dict.fromkeys((node["address"], node["port"]) for node in to_check))
    progress = log.Progress(label, len(endpoints), "server", "alive")

    def work(endpoint):
        ok = check_one({"address": endpoint[0], "port": endpoint[1]}, timeout)
        progress.tick(ok)
        log.debug("tcp " + endpoint[0] + ":" + str(endpoint[1]) + " " + ("alive" if ok else "dead"))
        return ok

    with ThreadPoolExecutor(max_workers=parallel) as pool:
        results = dict(zip(endpoints, pool.map(work, endpoints)))
    progress.finish()
    alive = [node for node in to_check if results[(node["address"], node["port"])]]
    return alive, skipped
