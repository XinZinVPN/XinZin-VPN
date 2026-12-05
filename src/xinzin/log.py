import os

state = {"group": False}
notes = []


def section(title):
    if state["group"]:
        print("::endgroup::", flush=True)
    print("::group::" + title, flush=True)
    state["group"] = True


def end_sections():
    if state["group"]:
        print("::endgroup::", flush=True)
        state["group"] = False


def crossed(previous, done, total, parts=4):
    return done >= total or previous * parts // total < done * parts // total


def note(label, value):
    notes.append((label, value))


def write_summary():
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path or not notes:
        return
    lines = ["| Stage | Result |", "| --- | --- |"] + ["| " + str(label) + " | " + str(value) + " |" for label, value in notes]
    with open(path, "a", encoding="utf-8") as file:
        file.write("\n".join(lines) + "\n")
