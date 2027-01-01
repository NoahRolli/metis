"""Web search: starts only on a clear request, and passes on short quotes."""

import importlib.util
import sys
import types
from pathlib import Path

ROOT = Path(__file__).parents[1] / "homeassistant/custom_components/metis"


def _load():
    """The module without Home Assistant: only parse() and summarize() are used here."""
    saved = dict(sys.modules)
    try:
        for name in ("aiohttp", "homeassistant", "homeassistant.helpers",
                     "homeassistant.helpers.aiohttp_client"):
            sys.modules[name] = types.ModuleType(name)
        sys.modules["aiohttp"].ClientTimeout = lambda **kw: None
        sys.modules["homeassistant.helpers.aiohttp_client"].async_get_clientsession = None
        package = types.ModuleType("metis_ha")
        package.__path__ = [str(ROOT)]
        sys.modules["metis_ha"] = package
        spec = importlib.util.spec_from_file_location("metis_ha.websearch", ROOT / "websearch.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.modules.clear()
        sys.modules.update(saved)


web = _load()


def test_requests():
    for text, query in {
        "Search the web for the opening hours of Zoo Basel.": "the opening hours of Zoo Basel",
        "Can you please search the internet for a pasta recipe?": "a pasta recipe",
        "okay, search online for Daedalus": "Daedalus",
        "Look up who won the Tour de France.": "who won the Tour de France",
        "look up the news online for me": "the news",
        "Google the height of the Matterhorn": "the height of the Matterhorn",
        "do a web search for ESP32 boards please": "ESP32 boards",
        "search for cheap flights on the internet": "cheap flights",
        "Metis, check the internet for train delays": "train delays",
    }.items():
        assert web.parse(text) == query, (text, web.parse(text))


def test_everything_else_stays_in_the_house():
    for text in ("turn on the kitchen", "tell me a story", "what is the web",
                 "arm search for the scissors", "search for the scissors",
                 "diary today I searched the web for shoes", "look at the kitchen",
                 "do you remember the recipe", "search the web", "open Pallas",
                 "look up my last diary entry", "look up the note about the arm"):
        assert web.parse(text) is None, (text, web.parse(text))


def test_summary():
    data = {
        "answers": [{"answer": "42"}],
        "infoboxes": [{"infobox": "Basel", "content": "City in   Switzerland."}],
        "results": [
            {"title": "Zoo", "content": "Open daily. " * 100,
             "url": "https://www.zoobasel.ch/x?y", "publishedDate": "2026-12-30T00:00:00"},
            {"title": "No text", "content": "", "url": "https://a.example"},
        ] + [{"title": f"T{i}", "content": "c", "url": "https://b.example"} for i in range(9)],
    }
    lines = web.summarize(data)
    assert lines[0] == "- Direct answer: 42" and lines[1] == "- Basel: City in Switzerland."
    assert lines[2].startswith("- zoobasel.ch, 2026-12-30: Zoo. Open daily.")
    assert lines[2].endswith(" ...")
    assert len(lines) == web.MAX_RESULTS and "No text" not in " ".join(lines)
    assert web.summarize({}) == []
