"""Repairing misheard search words: small corrections only."""

import importlib.util
import sys
import types
from pathlib import Path

ROOT = Path(__file__).parents[1] / "homeassistant/custom_components/metis"


def _load():
    """The module without Home Assistant: only accept() is used here."""
    saved = dict(sys.modules)
    try:
        package = types.ModuleType("metis_ha")
        package.__path__ = [str(ROOT)]
        package.agents = types.ModuleType("metis_ha.agents")
        sys.modules.update({"metis_ha": package, "metis_ha.agents": package.agents})
        path = ROOT / "searchwords.py"
        spec = importlib.util.spec_from_file_location("metis_ha.searchwords", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.modules.clear()
        sys.modules.update(saved)


accept = _load().accept


def test_repairs():
    for query, reply, expected in (
        ("opening hours of Sue Basel", "opening hours of Zoo Basel", "opening hours of Zoo Basel"),
        ("Sue Basel", '"Zoo Basel"', "Zoo Basel"),
        ("matter horn", "Matterhorn", "Matterhorn"),
        ("whether in Basel", "Search words: weather in Basel.", "weather in Basel"),
    ):
        assert accept(query, reply) == expected, (query, accept(query, reply))


def test_keeps_the_original():
    query = "opening hours of Zoo Basel"
    for reply in ("", query, "The zoo is open daily from eight to five.",
                  "opening hours of Zoo Basel Switzerland today 2027",
                  "Zoo Basel\nIt opens at eight."):
        assert accept(query, reply) == query, reply
    assert accept("train at 8", "train at 9") == "train at 8"
    assert accept("pasta", "Here is a recipe") == "pasta"
