import socket
from concurrent.futures import ThreadPoolExecutor

UDP_PROTOCOLS = {"hysteria", "hysteria2", "tuic"}


def check_one(node, timeout):
    try:
        with socket.create_connection((node["address"], node["port"]), timeout=timeout):
            return True
    except Exception:
        return False


def check_tcp(nodes, timeout, parallel):
    to_check = [node for node in nodes if node["protocol"] not in UDP_PROTOCOLS]
    skipped = [node for node in nodes if node["protocol"] in UDP_PROTOCOLS]
    endpoints = list(dict.fromkeys((node["address"], node["port"]) for node in to_check))
    with ThreadPoolExecutor(max_workers=parallel) as pool:
        results = dict(zip(endpoints, pool.map(lambda endpoint: check_one({"address": endpoint[0], "port": endpoint[1]}, timeout), endpoints)))
    alive = [node for node in to_check if results[(node["address"], node["port"])]]
    return alive, skipped
