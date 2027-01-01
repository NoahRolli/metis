#!/usr/bin/env python3
"""Asks every search engine from settings.yml once and shows which ones really answer.

    python3 check.py ["search words"]

Exit code 1 if none does. Needs nothing but Python.
"""

import json
import re
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import urlopen

URL = "http://127.0.0.1:8888/search"


def engines() -> list[str]:
    text = (Path(__file__).parent / "settings.yml").read_text()
    return re.findall(r"^\s*- name: (.+?)\s*$", text, re.M)


def ask(engine: str, query: str) -> tuple[int, str]:
    """Number of results, and where the first ones come from or what went wrong."""
    params = urlencode({"q": query, "engines": engine, "format": "json", "language": "en"})
    try:
        with urlopen(f"{URL}?{params}", timeout=20) as response:
            data = json.load(response)
    except (URLError, TimeoutError, ValueError) as err:
        return 0, f"no answer: {err}"
    # SearXNG asks all engines if it does not know this one: count only its own results
    found = [r for r in data.get("results") or [] if engine in (r.get("engines") or [])]
    sites = [urlsplit(r.get("url") or "").hostname or "?" for r in found[:3]]
    errors = [why for _, why in data.get("unresponsive_engines") or []]
    return len(found), ", ".join(sites) or "; ".join(errors) or "nothing found"


def main() -> int:
    query = " ".join(sys.argv[1:]) or "Zoo Basel opening hours"
    working = 0
    print(f'Test search: "{query}"')
    for engine in engines():
        start = time.monotonic()
        count, detail = ask(engine, query)
        working += count > 0
        print(f"  {'ok ' if count else '-- '} {engine:<11} {count:>3} results  "
              f"{time.monotonic() - start:4.1f} s  {detail}")
        time.sleep(1)
    print(f"{working} search engines answer.")
    return 0 if working else 1


if __name__ == "__main__":
    sys.exit(main())
