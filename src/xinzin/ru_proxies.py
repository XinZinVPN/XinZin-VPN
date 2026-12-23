import ipaddress
import random
from urllib.parse import unquote, urlsplit

PROXY_SCHEMES = {"socks4", "socks5", "http", "https"}


def is_public(host):
    try:
        return ipaddress.ip_address(host).is_global
    except ValueError:
        return "." in host and not host.endswith((".local", ".localhost", ".internal"))


def parse_proxies(text, source_name, default_scheme):
    nodes = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        link = line if "://" in line else default_scheme + "://" + line
        try:
            parts = urlsplit(link)
            host, port = parts.hostname, parts.port
        except ValueError:
            continue
        if parts.scheme not in PROXY_SCHEMES or not host or not port or not is_public(host):
            continue
        schemes = ["http", "https"] if parts.scheme == "https" else [parts.scheme]
        for scheme in schemes:
            nodes.append({"protocol": scheme, "address": host, "port": port, "link": scheme + "://" + parts.netloc, "name": "", "source": source_name})
    return nodes


def limit_proxies(groups, limit):
    chosen = {}
    for nodes in groups:
        shuffled = list(nodes)
        random.shuffle(shuffled)
        for node in shuffled:
            if len(chosen) >= limit:
                return list(chosen.values())
            chosen.setdefault((node["protocol"], node["address"], node["port"]), node)
    return list(chosen.values())


def build_proxy_outbound(link, tag):
    parts = urlsplit(link)
    kind = "socks" if parts.scheme.startswith("socks") else "http"
    outbound = {"type": kind, "tag": tag, "server": parts.hostname, "server_port": parts.port}
    if kind == "socks":
        outbound["version"] = "5" if parts.scheme == "socks5" else "4a"
    if parts.username:
        outbound["username"] = unquote(parts.username)
        if parts.password and parts.scheme != "socks4":
            outbound["password"] = unquote(parts.password)
    if parts.scheme == "https":
        outbound["tls"] = {"enabled": True, "insecure": True}
    return outbound
