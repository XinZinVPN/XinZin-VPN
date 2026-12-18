import json
import time

import log


def node_key(node):
    return node["address"] + ":" + str(node["port"])


def load_ages(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except Exception as error:
        log.error("cache", "cannot read " + path.name + ": " + type(error).__name__ + " " + str(error)[:100])
        return {}


def mark_new(nodes, path, new_hours, grace_hours):
    now = time.time()
    ages = {key: value for key, value in load_ages(path).items() if now - value[1] <= grace_hours * 3600}
    for node in nodes:
        key = node_key(node)
        first = ages.get(key, [now, now])[0]
        node["is_new"] = now - first < new_hours * 3600
        ages[key] = [first, now]
    return ages


def save_ages(path, ages):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(ages, sort_keys=True, separators=(",", ":")), encoding="utf-8")
