import os
import threading
import time
import traceback
from collections import Counter

state = {"group": False, "debug": os.environ.get("XINZIN_DEBUG", "").strip().lower() in ("1", "true", "yes")}
notes = []
timeline = []
errors = []
warnings = []
runtime = Counter()
runtime_lock = threading.Lock()


def section(title):
    timeline.append((title, time.time()))
    if state["group"]:
        print("::endgroup::", flush=True)
    print("::group::" + title, flush=True)
    state["group"] = True


def end_sections():
    if state["group"]:
        print("::endgroup::", flush=True)
        state["group"] = False


def set_debug(value):
    state["debug"] = state["debug"] or bool(value)


def debug_enabled():
    return state["debug"]


def debug(message):
    if state["debug"]:
        print("    [debug] " + str(message), flush=True)


def error(stage, message):
    errors.append((stage, str(message)))
    print("[ERROR] " + stage + ": " + str(message)[:600], flush=True)


def warn(stage, message):
    warnings.append((stage, str(message)))
    print("[WARN] " + stage + ": " + str(message)[:600], flush=True)


def runtime_error(stage, kind, message):
    with runtime_lock:
        runtime[(stage, kind)] += 1
    print("[RuntimeError] " + stage + ": " + kind + ": " + str(message)[:600], flush=True)


def error_traceback(stage):
    text = traceback.format_exc()
    errors.append((stage, text.strip().splitlines()[-1]))
    print("[ERROR] " + stage + ": unexpected exception\n" + text, flush=True)


def crossed(previous, done, total, parts=4):
    return done >= total or previous * parts // total < done * parts // total


def note(label, value):
    notes.append((label, value))


def plural(count, word):
    return str(count) + " " + (word if count == 1 else word + "s")


class Progress:
    def __init__(self, label, total, unit="server", passed_word="passed"):
        self.label = label
        self.total = total
        self.unit = unit
        self.passed_word = passed_word
        self.done = 0
        self.passed = 0
        self.last = 0
        self.started = time.time()
        self.lock = threading.Lock()
        print(label + ": testing " + plural(total, unit) + ":", flush=True)

    def tick(self, ok=False):
        with self.lock:
            self.done += 1
            if ok:
                self.passed += 1
            percent = self.done * 100 // self.total if self.total else 100
            if percent > self.last or self.done >= self.total:
                self.last = percent
                print("  " + str(percent) + "% " + plural(self.done, self.unit) + " tested, " + self.passed_word + " " + str(self.passed), flush=True)

    def snapshot(self):
        with self.lock:
            return (self.done, self.passed, self.last)

    def restore(self, snapshot):
        with self.lock:
            self.done, self.passed, self.last = snapshot

    def finish(self):
        spent = round(time.time() - self.started)
        print("  " + self.label + " finished: " + str(self.done) + " of " + str(self.total) + " tested, " + self.passed_word + " " + str(self.passed) + ", " + str(spent) + " s", flush=True)


def write_summary():
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    lines = []
    if notes:
        lines += ["| Stage | Result |", "| --- | --- |"] + ["| " + str(label) + " | " + str(value) + " |" for label, value in notes]
    for title, items in (("Runtime errors", errors), ("Warnings", warnings)):
        lines += ["", "### " + title + " (" + str(len(items)) + ")"]
        if not items:
            lines.append("None")
            continue
        lines += ["| Stage | Message | Count |", "| --- | --- | --- |"]
        for (stage, message), count in Counter((stage, message[:160].replace("|", "/").replace("\n", " ")) for stage, message in items).most_common(30):
            lines.append("| " + stage + " | " + message + " | " + str(count) + " |")
    if runtime:
        lines += ["", "### RuntimeError", "| Stage | Kind | Count |", "| --- | --- | --- |"]
        lines += ["| " + stage + " | " + kind + " | " + str(count) + " |" for (stage, kind), count in runtime.most_common()]
    with open(path, "a", encoding="utf-8") as file:
        file.write("\n".join(lines) + "\n")
