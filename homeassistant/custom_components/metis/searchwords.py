"""Corrects misheard search words before they go out ("Sue Basel" -> "Zoo Basel").

Whisper writes what it hears, and an accent makes that go wrong with names. The local
language model knows which names exist. It may only repair: a suggestion that changes too
much, adds words or touches a number is thrown away and the original is searched.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from . import agents

TIMEOUT = 6.0  # seconds: then the words are searched as they were heard
_LABEL = re.compile(r"^(?:corrected |correct )?(?:search words?|search|query|corrected)\s*:\s*", re.I)


async def repair(hass, agent_id, query: str, user_input) -> str:
    reply = await agents.ask_once(hass, agent_id, _prompt(hass, query), user_input, TIMEOUT)
    return accept(query, reply or "")


def _prompt(hass, query: str) -> str:
    return (
        "Speech recognition wrote down these words for a web search:\n"
        f"{query}\n\n"
        "The speaker has a Swiss German accent and is in the time zone "
        f"{hass.config.time_zone}. If a word was clearly misheard, replace it with the "
        "similar-sounding word or name that was meant, for example \"whether in Bozzle\" "
        "becomes \"weather in Basel\". Change nothing else: do not add words, do not answer "
        "the question, do not touch numbers. If everything makes sense, repeat it unchanged. "
        "Reply with the search words only."
    )


def accept(query: str, reply: str) -> str:
    """The suggestion if it is a small repair of the query, otherwise the query."""
    lines = [line for line in reply.splitlines() if line.strip()]
    if len(lines) != 1:
        return query
    new = _LABEL.sub("", lines[0].strip().strip("*\"'` ")).strip("*\"'` .!?")
    old_words, new_words = _words(query), _words(new)
    if not new_words or abs(len(new_words) - len(old_words)) > 1:
        return query
    if re.findall(r"\d+", query) != re.findall(r"\d+", new):
        return query
    kept = len(set(old_words) & set(new_words))
    similar = SequenceMatcher(None, "".join(old_words), "".join(new_words)).ratio()
    if kept * 2 >= max(len(set(old_words)), len(set(new_words))) or similar >= 0.7:
        return new
    return query


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", text.lower())
