import json
import time

import log


def load_pool(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except Exception as error:
        log.error("Russian pool", "cannot read " + path.name + ": " + type(error).__name__ + " " + str(error)[:100])
        return {}
    return data if isinstance(data, dict) else {}


def save_pool(path, pool, max_size):
    if len(pool) > max_size:
        keep = sorted(pool.items(), key=lambda item: -item[1].get("last_ok", 0))[:max_size]
        pool.clear()
        pool.update(keep)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(pool, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")


def key_of(node):
    return node["address"] + ":" + str(node["port"])


def pool_nodes(pool):
    nodes = []
    for key, entry in pool.items():
        try:
            address, port = key.rsplit(":", 1)
            nodes.append({"protocol": entry["protocol"], "address": address, "port": int(port), "link": entry["link"], "name": "", "source": "RU-pool"})
        except Exception as error:
            log.error("Russian pool", "bad entry " + key + ": " + type(error).__name__)
    return nodes


def add_found(pool, nodes):
    added = 0
    for node in nodes:
        key = key_of(node)
        entry = pool.get(key)
        if entry is None:
            added += 1
            entry = {"first_seen": time.time()}
            pool[key] = entry
        entry.update({"protocol": node["protocol"], "link": node["link"], "fails": 0, "last_ok": time.time()})
    return added


def update_checked(pool, nodes, max_fails):
    stats = {"alive": 0, "failed now": 0, "removed (dead)": 0, "removed (exit is not RU)": 0}
    for node in nodes:
        key = key_of(node)
        entry = pool.get(key)
        if entry is None:
            continue
        exit_country = node.get("ru_exit")
        if exit_country and exit_country != "RU":
            del pool[key]
            stats["removed (exit is not RU)"] += 1
        elif node.get("ru_ok"):
            entry["fails"] = 0
            entry["last_ok"] = time.time()
            stats["alive"] += 1
        else:
            entry["fails"] = entry.get("fails", 0) + 1
            stats["failed now"] += 1
            if entry["fails"] >= max_fails:
                del pool[key]
                stats["removed (dead)"] += 1
    return stats
