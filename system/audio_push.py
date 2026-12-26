#!/usr/bin/env python3
"""Moves Metis voice recordings from Talos to Daedalus (encrypted tresor on Olymp).

Home Assistant writes each voice request as WAV into a RAM disk (tmpfs), never to the
SD card. This script runs every minute: it sends finished recordings to Daedalus,
which attaches them to the matching journal entry, and then deletes them here.
Recordings without a journal entry (private sentences, noise) are deleted unsent by
Daedalus' answer (404) or after ten minutes at the latest.

URL and token come from the Metis integration options (journal), so no second secret.

The exact transcript by the large Whisper model on Thoth is a separate step (exact.py):
at night for everything, during the day only on request.
"""

import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

CONFIG = Path(os.environ.get("HA_CONFIG", "/mnt/ha-data/homeassistant/config"))
REC_DIR = CONFIG / "assist_rec"
SETTLE = 20  # seconds: recording must be this old (finished, journal entry sent)
GIVE_UP = 600  # seconds: older recordings are deleted without sending


def journal_target():
    entries = json.loads((CONFIG / ".storage" / "core.config_entries").read_text())["data"]["entries"]
    for e in entries:
        if e.get("domain") == "metis":
            opts = e.get("options") or {}
            return (opts.get("journal_url") or "").rstrip("/"), opts.get("journal_token") or ""
    return "", ""


def send(url, token, wav: Path) -> int:
    query = f"ts={wav.stat().st_mtime:.3f}"
    req = urllib.request.Request(
        f"{url}/api/metis/audio?{query}", data=wav.read_bytes(), method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "audio/wav"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15, context=ssl.create_default_context()) as r:
            return r.status
    except urllib.error.HTTPError as err:
        return err.code
    except (urllib.error.URLError, OSError):
        return 0  # Olymp not reachable: try again next minute


def recordings():
    """One file per pipeline run: the largest WAV per run folder."""
    runs = {}
    for wav in REC_DIR.rglob("*.wav"):
        key = wav.parent if wav.parent != REC_DIR else wav
        runs.setdefault(key, []).append(wav)
    return runs


def remove(key: Path, files):
    for f in files:
        f.unlink(missing_ok=True)
    if key.is_dir() and key != REC_DIR:
        for leftover in key.iterdir():
            leftover.unlink(missing_ok=True)
        key.rmdir()


def main() -> int:
    if not REC_DIR.is_dir():
        return 0
    url, token = journal_target()
    now = time.time()
    for key, files in recordings().items():
        age = now - max(f.stat().st_mtime for f in files)
        if age < SETTLE:
            continue
        if age > GIVE_UP or not (url and token):
            remove(key, files)
            continue
        status = send(url, token, max(files, key=lambda f: f.stat().st_size))
        if status in (200, 404, 422):  # stored, no entry (private/noise) or unusable: never keep
            remove(key, files)
        elif status:
            print(f"Daedalus answered HTTP {status}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
