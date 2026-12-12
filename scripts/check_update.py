#!/usr/bin/env python3
"""Report a stable vlogcut release to the calling agent. Never install anything."""
import argparse
from contextlib import contextmanager
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import tempfile
import time
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.github.com/repos/zyp5511/vlogcut/releases/latest"
RELEASES = "https://github.com/zyp5511/vlogcut/releases/tag/v"
DAY = 86400


def version(value):
    if isinstance(value, str) and re.fullmatch(r"v?[0-9]{1,9}(?:\.[0-9]{1,9}){2}", value):
        return tuple(map(int, value.lstrip("v").split(".")))
    return ()


def latest_release():
    # Fixed public URL. No credentials, local version, project paths or media.
    request = Request(API, headers={"Accept": "application/vnd.github+json",
                                    "User-Agent": "vlogcut-update-check"})
    with urlopen(request, timeout=2) as response:
        return json.loads(response.read(131072))


def highlights(body):
    """Only expose short, plain release bullets as untrusted display text."""
    notes = {}
    lang = None
    for line in body.splitlines() if isinstance(body, str) else ():
        if line.startswith("#"):
            lang = {"简体中文": "zh", "English": "en"}.get(line.lstrip("# ").strip())
        if lang and line.startswith("- ") and len(notes.get(lang, [])) < 4:
            item = line[2:].strip()
            if 0 < len(item) <= 220 and item.isprintable() and not re.search(r"[<>`]|https?://", item):
                notes.setdefault(lang, []).append(item)
    return notes


def save(path, state):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as tmp:
        json.dump(state, tmp)
    try:
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def check(current, cache, *, now, fetch, force=False):
    result = {"current": current, "latest": None, "notify": False, "status": "unavailable"}
    if not version(current):
        return result
    try:
        state = json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    if not isinstance(state, dict):
        state = {}
    last = state.get("checked")
    fresh = isinstance(last, (float, int)) and now - DAY < last <= now
    old = version(state.get("installed"))
    if force or not fresh:
        state.update(checked=now, latest=None, notes={})
        try:
            data = fetch()
            if (isinstance(data, dict) and not data.get("draft") and not data.get("prerelease")
                    and version(data.get("tag_name"))):
                state["latest"] = data["tag_name"].lstrip("v")
                state["notes"] = highlights(data.get("body"))
        except (OSError, HTTPException, ValueError, RecursionError):
            pass  # Cache failures too. A failed check never blocks editing.
    latest = state.get("latest")
    if version(latest):
        available = version(latest) > version(current)
        result.update(latest=latest, status="available" if available else "current")
        if available and (force or version(state.get("announced")) < version(latest)):
            result.update(notify=True, url=RELEASES + latest, highlights=state.get("notes", {}))
            state["announced"] = latest
    if old and version(current) > old and not result["notify"]:
        result.update(notify=True, status="upgraded", url=RELEASES + current.lstrip("v"))
    if not old or version(current) > old:
        state["installed"] = current
    if force or not fresh or old != version(state.get("installed")) or result["notify"]:
        save(cache, state)
    return result


@contextmanager
def claim(path):
    # Serialize agents sharing a cache. Skip a busy check and recover stale locks.
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = path.with_suffix(".lock")
    if lock.exists() and time.time() - lock.stat().st_mtime > 120:
        lock.rmdir()
    lock.mkdir(mode=0o700)
    try:
        yield
    finally:
        lock.rmdir()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="Manually refresh and show available updates.")
    parser.add_argument("--offline", action="store_true", help="Print the local version without networking.")
    args = parser.parse_args()
    result = {"notify": False, "status": "unavailable", "latest": None}
    try:
        current = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        result["current"] = current
        if args.offline or os.environ.get("VLOGCUT_NO_UPDATE_CHECK") == "1":
            result["status"] = "disabled"
        elif version(current):
            base = os.environ.get("XDG_CACHE_HOME") or os.environ.get("LOCALAPPDATA")
            cache = (Path(base) if base else Path.home() / ".cache") / "vlogcut" / "updates.json"
            with claim(cache):
                result = check(current, cache, now=time.time(), fetch=latest_release, force=args.force)
    except (OSError, RuntimeError, ValueError, OverflowError):
        pass
    print(json.dumps(result))


if __name__ == "__main__":
    main()
