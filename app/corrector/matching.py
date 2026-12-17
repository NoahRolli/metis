"""Text normalisation and similarity scoring.

Separated from the corrector so that a phonetic comparison (Double
Metaphone) can be added here without touching the command logic.
"""

import re
from difflib import SequenceMatcher

import jellyfish

from app.config import settings

NUMBER_WORDS = {
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
    "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
    "won": "1", "too": "2", "ate": "8",
}

FILLER = {"the", "a", "an", "please", "of", "my", "to", "for",
          "um", "uh", "uhm", "umm", "er", "erm", "ah", "hmm"}

_BULB_SUFFIX = re.compile(r"(\d)\s+([ab])\b")
_INDEX = re.compile(r"\s*(\d+[ab]?)$")


def normalize(text: str) -> str:
    """Brings raw transcript text into a comparable form."""
    text = text.lower()
    text = re.sub(r"[^a-z0-9%\s]", " ", text)
    tokens = []
    for token in text.split():
        if token in FILLER:
            continue
        tokens.append(NUMBER_WORDS.get(token, token))
    text = " ".join(tokens)
    text = _BULB_SUFFIX.sub(r"\1\2", text)   # "1 a" -> "1a"
    return re.sub(r"\s+", " ", text).strip()


def split_index(expression: str) -> tuple[str, str | None]:
    """Separates a trailing number from the rest.

    "bedroom 2" -> ("bedroom", "2"), "library 1b" -> ("library", "1b"),
    "kitchen" -> ("kitchen", None).
    """
    match = _INDEX.search(expression)
    if not match:
        return expression, None
    return expression[: match.start()].strip(), match.group(1)


def phonetic(text: str) -> str:
    """Metaphone code of an expression, words joined without spaces."""
    return "".join(jellyfish.metaphone(token) for token in text.split())


def similarity(a: str, b: str) -> float:
    """Similarity of two expressions by spelling and by sound.

    Speech recognition regularly splits compound names ("bedroom" ->
    "bad room") or swaps similar-sounding words ("living" -> "leaving").
    Both are compared without spaces, once as letters and once as
    Metaphone code; the better value counts. A sound match is weighted
    slightly lower because it is coarser, and very short codes are
    ignored because too many words share them.
    """
    lexical = SequenceMatcher(None, a.replace(" ", ""), b.replace(" ", "")).ratio()
    code_a, code_b = phonetic(a), phonetic(b)
    if min(len(code_a), len(code_b)) < settings.phonetic_min_length:
        return lexical
    sound = SequenceMatcher(None, code_a, code_b).ratio() * settings.phonetic_weight
    return max(lexical, sound)


def score(expression: str, alias: str) -> float:
    """How well an expression matches an alias.

    Wording is compared loosely, because misheard words are the normal
    case. A trailing number is compared strictly, because a wrong one
    would switch the wrong lamp.
    """
    expr_base, expr_index = split_index(expression)
    alias_base, alias_index = split_index(alias)
    base = similarity(expr_base, alias_base)
    if any(not _covered(t, alias_base) for t in expr_base.split()):
        base *= settings.unknown_word_penalty
    if expr_index == alias_index:
        return base
    return base * settings.index_mismatch_penalty


GENERIC = {"light", "lights", "lamp", "lamps"}


def _covered(token: str, alias: str) -> bool:
    """Whether a spoken word is explained by the alias.

    Accepts generic words, parts of compounds ("room" in "bedroom"),
    near spellings and similar sounds ("bad" ~ "bed"). Anything else
    is an unknown word: "garage" must never fall back to "all lights".
    """
    if token in GENERIC or token in alias.replace(" ", ""):
        return True
    if any(SequenceMatcher(None, token, t).ratio() >= 0.75 for t in alias.split()):
        return True
    code = jellyfish.metaphone(token)
    return len(code) >= 2 and code in phonetic(alias)
