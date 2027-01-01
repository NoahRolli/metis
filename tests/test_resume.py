"""Interrupted answers: continue at the right sentence, only when it makes sense."""

import importlib.util
from pathlib import Path

PATH = Path(__file__).parents[1] / "homeassistant/custom_components/metis/resume.py"
spec = importlib.util.spec_from_file_location("metis_resume", PATH)
resume = importlib.util.module_from_spec(spec)
spec.loader.exec_module(resume)

STORY = ("Daedalus was an inventor. He built the labyrinth on Crete. The king would not let him leave. "
         "So he made wings of feathers and wax. Icarus flew too high.")


def _cut(seconds=5.0):
    r = resume.Resume()
    assert r.speech("a", "llm", STORY) == STORY
    r.interrupted("a", str(seconds * 1000))  # the satellite sends text
    return r


def test_continues_at_the_interrupted_sentence():
    assert resume.rest_of(STORY, 0) == STORY
    assert resume.rest_of(STORY, 5.0).startswith("The king would")
    assert resume.rest_of(STORY, 999) == ""
    assert resume.rest_of("One line\nsecond line", 1.0) == "second line"


def test_command_then_rest():
    r = _cut()
    said = r.speech("a", "command", "Turned off the light.")
    assert said.startswith("Turned off the light. Now, where were we? The king would")
    assert r.speech("a", "command", "Turned on the light.") == "Turned on the light."  # only once


def test_can_be_interrupted_again():
    r = _cut()
    r.speech("a", "command", "Turned off the light.")
    r.interrupted("a", 5500)
    assert r.wanted("a", "continue").startswith("So he made wings")


def test_new_question_keeps_the_rest_for_continue():
    r = _cut()
    assert r.speech("a", "llm", "It is late.") == "It is late."
    assert r.wanted("a", "please continue with the story").startswith("The king")
    assert r.wanted("a", "continue") is None


def test_phrases():
    for text in ("continue", "okay go on", "now please continue with the recipe", "keep going", "can you continue"):
        assert _cut().wanted("a", text), text
    for text in ("go on with the kitchen", "resume the music", "turn on alexandria", "how do i continue my studies"):
        assert _cut().wanted("a", text) is None, text
    assert resume.Resume().wanted("a", "continue") is None  # nothing interrupted: Thoth answers


def test_noise_goodbye_and_bad_data():
    assert _cut().speech("a", "noise", "").startswith("The king")  # woken by mistake
    assert _cut().speech("a", "clarify", "Did you mean Tolomeo?") == "Did you mean Tolomeo?"
    r = _cut()
    r.drop("a")
    assert r.speech("a", "command", "Done.") == "Done."
    r = resume.Resume()
    r.interrupted("a", 5000)  # nothing long was spoken
    r.speech("a", "llm", STORY)
    r.interrupted("a", "nonsense")
    r.interrupted(None, None)
    assert r.speech("a", "command", "Done.") == "Done."
