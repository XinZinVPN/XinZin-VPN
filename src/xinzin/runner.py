import json
import os
import socket
import subprocess
import tempfile
import time
import urllib.request

import log
from singbox import base_config

BASE_PORT = 20000
CHAIN_TAG = "RU_VANTAGE"
UDP_TYPES = {"hysteria", "hysteria2", "tuic"}
CONTROL_URLS = ["http://connectivitycheck.gstatic.com/generate_204", "http://detectportal.firefox.com/success.txt"]


class VantageDown(Exception):
    pass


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


def is_chained(outbound, chain):
    return chain is not None and outbound.get("type") not in UDP_TYPES


def build_singbox_run_config(outbounds, chain=None):
    items = []
    for outbound in outbounds:
        item = dict(outbound)
        if is_chained(outbound, chain):
            item["detour"] = CHAIN_TAG
        items.append(item)
    if chain is not None:
        items.append(chain.outbound())
    config = base_config(items)
    for index, outbound in enumerate(outbounds):
        inbound_tag = "in-" + str(index)
        config["inbounds"].append({"type": "mixed", "tag": inbound_tag, "listen": "127.0.0.1", "listen_port": BASE_PORT + index})
        config["route"]["rules"].append({"inbound": [inbound_tag], "action": "route", "outbound": outbound["tag"]})
    if chain is not None:
        config["inbounds"].append({"type": "mixed", "tag": "in-control", "listen": "127.0.0.1", "listen_port": BASE_PORT + len(outbounds)})
        config["route"]["rules"].append({"inbound": ["in-control"], "action": "route", "outbound": CHAIN_TAG})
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
    def __init__(self, batch, chain=None):
        self.outbounds = [outbound for _, outbound in batch]
        self.engine = engine_of(batch[0][0]) if batch else "singbox"
        self.name = "xray" if self.engine == "xray" else "sing-box"
        self.chain = chain if self.engine == "singbox" else None
        self.chained = [is_chained(outbound, self.chain) for outbound in self.outbounds]
        self.control_port = BASE_PORT + len(self.outbounds)
        self.process = None
        self.path = None
        self.errors = None
        self.ready = False

    def __enter__(self):
        if self.engine == "xray":
            config = build_xray_run_config(self.outbounds)
            command = ["xray", "run", "-c"]
            last_port = BASE_PORT + len(self.outbounds) - 1
        else:
            config = build_singbox_run_config(self.outbounds, self.chain)
            command = ["sing-box", "run", "-c"]
            last_port = self.control_port if self.chain is not None else BASE_PORT + len(self.outbounds) - 1
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(config, handle)
            self.path = handle.name
        self.errors = tempfile.TemporaryFile()
        try:
            self.process = subprocess.Popen(command + [self.path], stdout=subprocess.DEVNULL, stderr=self.errors)
        except OSError as error:
            log.error("runner", self.name + " could not be launched: " + str(error))
            return self
        self.ready = wait_for_ports(self.process, last_port)
        if not self.ready:
            code = self.process.poll()
            self.errors.seek(0)
            tail = self.errors.read().decode("utf-8", errors="replace").strip()[-300:].replace("\n", " | ")
            log.error("runner", self.name + (" exited with code " + str(code) if code is not None else " did not open its ports in 30 s") + " for a batch of " + str(len(self.outbounds)) + ": " + tail)
        return self

    def control_ok(self, timeout=10):
        if self.chain is None or not self.ready:
            return False
        proxy = "http://127.0.0.1:" + str(self.control_port)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
        for url in CONTROL_URLS:
            try:
                with opener.open(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=timeout) as response:
                    if response.status in (200, 204):
                        return True
            except Exception:
                continue
        return False

    def __exit__(self, exc_type, exc, traceback):
        if self.process is not None:
            if self.ready and self.process.poll() is not None:
                self.errors.seek(0)
                tail = self.errors.read().decode("utf-8", errors="replace").strip()[-300:].replace("\n", " | ")
                log.runtime_error("runner", self.name + " crashed during a batch", "exit code " + str(self.process.returncode) + ", " + str(len(self.outbounds)) + " servers: " + tail)
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
        if self.path:
            os.remove(self.path)
        if self.errors is not None:
            self.errors.close()
        return False
