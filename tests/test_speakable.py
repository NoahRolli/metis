"""Answers from the language model are read out: no markup, no links, no emoji."""

import importlib.util
from pathlib import Path

PATH = Path(__file__).parents[1] / "homeassistant/custom_components/metis/speakable.py"
spec = importlib.util.spec_from_file_location("metis_speakable", PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
speakable = module.speakable


def test_plain_text_stays():
    assert speakable("Turned off the light.") == "Turned off the light."
    assert speakable("It's 3 - 4 minutes, isn't it?") == "It's 3 - 4 minutes, isn't it?"


def test_markup_and_lists():
    text = "## Recipe\n\n- **Garlic**\n* Spinach, fresh\n\n1. Boil the *pasta*.\n2. Enjoy! 🍝"
    assert speakable(text) == "Recipe. Garlic. Spinach, fresh. 1. Boil the pasta. 2. Enjoy!"


def test_links_and_leftovers():
    text = "See [this page](https://example.org/a) or https://example.org"
    assert speakable(text) == "See this page or a link."
    assert speakable("") == ""
    assert speakable("***") == "***"  # never empty for a text that is not


def test_pause_between_paragraphs():
    text = "Turned off the light.\n\nNow, where were we?\n \n\nThe king\nleft."
    assert speakable(text, " [pause:0.8s] ") == (
        "Turned off the light. [pause:0.8s] Now, where were we? [pause:0.8s] The king. left.")
    assert speakable(text) == "Turned off the light. Now, where were we? The king. left."
    assert speakable("One line.\n\n", " [pause:0.8s] ") == "One line."
