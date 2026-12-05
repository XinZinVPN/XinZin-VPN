import json
import os
import socket
import subprocess
import tempfile
import time

from singbox import base_config

BASE_PORT = 20000


def engine_of(node):
    return node.get("engine", "singbox")


def make_batches(pairs, size):
    groups = {}
    for pair in pairs:
        groups.setdefault(engine_of(pair[0]), []).append(pair)
    batches = []
    for items in groups.values():
        for start in range(0, len(items), size):
            batches.append(items[start:start + size])
    return batches


def build_singbox_run_config(outbounds):
    config = base_config(outbounds)
    for index, outbound in enumerate(outbounds):
        inbound_tag = "in-" + str(index)
        config["inbounds"].append({"type": "mixed", "tag": inbound_tag, "listen": "127.0.0.1", "listen_port": BASE_PORT + index})
        config["route"]["rules"].append({"inbound": [inbound_tag], "action": "route", "outbound": outbound["tag"]})
    return config


def build_xray_run_config(outbounds):
    inbounds = []
    rules = []
    for index, outbound in enumerate(outbounds):
        inbound_tag = "in-" + str(index)
        inbounds.append({"tag": inbound_tag, "listen": "127.0.0.1", "port": BASE_PORT + index, "protocol": "http", "settings": {}})
        rules.append({"type": "field", "inboundTag": [inbound_tag], "outboundTag": outbound["tag"]})
    return {
        "log": {"loglevel": "none"},
        "inbounds": inbounds,
        "outbounds": outbounds + [{"tag": "direct", "protocol": "freedom"}],
        "routing": {"domainStrategy": "AsIs", "rules": rules},
    }


def wait_for_ports(process, last_port, timeout=30):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if process.poll() is not None:
            return False
        try:
            with socket.create_connection(("127.0.0.1", last_port), timeout=1):
                return True
        except OSError:
            time.sleep(0.3)
    return False


class ProxyBatch:
    def __init__(self, batch):
        self.outbounds = [outbound for _, outbound in batch]
        self.engine = engine_of(batch[0][0])
        self.name = "xray" if self.engine == "xray" else "sing-box"
        self.process = None
        self.path = None
        self.ready = False

    def __enter__(self):
        if self.engine == "xray":
            config = build_xray_run_config(self.outbounds)
            command = ["xray", "run", "-c"]
        else:
            config = build_singbox_run_config(self.outbounds)
            command = ["sing-box", "run", "-c"]
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(config, handle)
            self.path = handle.name
        try:
            self.process = subprocess.Popen(command + [self.path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            return self
        self.ready = wait_for_ports(self.process, BASE_PORT + len(self.outbounds) - 1)
        return self

    def __exit__(self, exc_type, exc, traceback):
        if self.process is not None:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
        if self.path:
            os.remove(self.path)
        return False
