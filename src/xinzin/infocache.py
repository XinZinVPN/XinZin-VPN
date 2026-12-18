import json
import time

import log
from age import node_key


def load_info(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except Exception as error:
        log.error("cache", "cannot read " + path.name + ": " + type(error).__name__ + " " + str(error)[:100])
        return {}


def get_fresh(info, node, field, ttl_hours):
    entry = info.get(node_key(node), {}).get(field)
    if not entry or time.time() - entry[-1] > ttl_hours * 3600:
        return None
    return entry[:-1]


def put(info, node, field, values):
    info.setdefault(node_key(node), {})[field] = list(values) + [time.time()]


def save_info(path, info, keep_hours=48):
    now = time.time()
    kept = {}
    for key, fields in info.items():
        fresh = {name: entry for name, entry in fields.items() if now - entry[-1] <= keep_hours * 3600}
        if fresh:
            kept[key] = fresh
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(kept, sort_keys=True, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
