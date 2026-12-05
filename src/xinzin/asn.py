import socket
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import dns.resolver

CYMRU = "origin.asn.cymru.com"


def resolve_ipv4(address):
    try:
        return socket.gethostbyname(address)
    except Exception:
        return None


def lookup_asn(ip):
    name = ".".join(reversed(ip.split("."))) + "." + CYMRU
    try:
        resolver = dns.resolver.Resolver()
        resolver.timeout = 3
        resolver.lifetime = 6
        answer = resolver.resolve(name, "TXT")
        text = b"".join(answer[0].strings).decode("utf-8", errors="replace")
        return text.split("|")[0].split()[0]
    except Exception:
        return None


def describe(node):
    ip = resolve_ipv4(node["address"])
    if ip is None:
        return None, None
    return ip, lookup_asn(ip)


def network_of(ip):
    return ".".join(ip.split(".")[:3])


def filter_by_asn(nodes, settings, lookup=describe):
    stats = Counter()
    if not settings.get("ru_asn_filter_enabled"):
        return nodes, stats
    with ThreadPoolExecutor(max_workers=settings["asn_lookup_parallel"]) as pool:
        results = list(pool.map(lookup, nodes))
    for node, (ip, asn) in zip(nodes, results):
        node["ip"] = ip
        node["asn"] = asn
    known = sum(1 for node in nodes if node["asn"])
    stats["asn found"] = known
    stats["asn not found (kept)"] = len(nodes) - known
    if known < len(nodes) * 0.5:
        stats["filter skipped: too few asn lookups answered"] = 1
        return nodes, stats
    proven = [node for node in nodes if node.get("ru_tested") and node["asn"]]
    if len(proven) < settings["ru_asn_min_evidence"]:
        stats["filter skipped: not enough proven servers (" + str(len(proven)) + ")"] = 1
        return nodes, stats
    proven_asn = Counter(node["asn"] for node in proven)
    proven_net = {network_of(node["ip"]) for node in proven}
    stats["proven servers"] = len(proven)
    stats["proven asn"] = len(proven_asn)
    kept = []
    removed_asn = Counter()
    for node in nodes:
        trusted = node.get("ru_tested") or not node["asn"] or network_of(node["ip"]) in proven_net or proven_asn[node["asn"]] >= settings["ru_asn_min_proven"]
        if trusted:
            kept.append(node)
            continue
        removed_asn[node["asn"]] += 1
    stats["removed: range has no proven servers"] = sum(removed_asn.values())
    if removed_asn:
        stats["top removed asn: " + ", ".join("AS" + asn + " x" + str(count) for asn, count in removed_asn.most_common(8))] = 1
    stats["top proven asn: " + ", ".join("AS" + asn + " x" + str(count) for asn, count in proven_asn.most_common(8))] = 1
    return kept, stats
