import urllib.request

import log


def count_published(url):
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "XinZinVPN"})
        with urllib.request.urlopen(request, timeout=30) as response:
            text = response.read().decode("utf-8", errors="replace")
    except Exception as error:
        log.error("publish", "cannot download the previous published list: " + type(error).__name__ + " " + str(error)[:100])
        return None
    return len([line for line in text.splitlines() if "://" in line and not line.startswith("#")])


def validate(lines):
    if not lines:
        return False, "the new list is empty"
    for line in lines:
        if "://" not in line:
            return False, "bad line: " + line[:60]
    return True, ""


def write_output(lines, directory, filename):
    directory.mkdir(parents=True, exist_ok=True)
    temp = directory / (filename + ".tmp")
    temp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    temp.replace(directory / filename)
