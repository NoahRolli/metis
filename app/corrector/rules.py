"""Rule based correction: the baseline.

Works without a model and without network access, so it behaves
identically in every environment. Any later model has to beat it.
"""

import re

from app.config import settings
from app.corrector.base import Candidate, Correction
from app.corrector.matching import normalize, score
from app.vocabulary import all_action_aliases, all_entity_aliases, resolve

_PERCENT = re.compile(r"(\d{1,3})\s*(?:percent|%)")


class RuleCorrector:
    """Corrects transcripts by matching them against the vocabulary."""

    name = "rules"

    def __init__(self) -> None:
        # Longest aliases first so that "turn off" wins over "turn on"
        # and no shorter prefix matches by accident.
        self._actions = sorted(
            all_action_aliases(), key=lambda pair: -len(pair[0])
        )
        self._entities = all_entity_aliases()

    def _rank(self, expression: str) -> list[Candidate]:
        """Best confidence per entity, highest first."""
        best: dict[str, float] = {}
        for alias, entity_id in self._entities:
            value = score(expression, alias)
            if value > best.get(entity_id, 0.0):
                best[entity_id] = value
        ranked = sorted(best.items(), key=lambda item: -item[1])
        return [Candidate(entity, round(value, 3)) for entity, value in ranked]

    def _split_action(self, norm: str) -> tuple[str | None, str]:
        """Finds the action at the start of the sentence."""
        for alias, action in self._actions:
            if norm.startswith(alias):
                return action, norm[len(alias):].strip()
        return None, norm

    def _decide(self, result: Correction, rest: str) -> None:
        """Command, clarification or noise, by confidence of the best match."""
        ranked = self._rank(rest)
        top = ranked[0]
        result.confidence = top.confidence

        # Long tail after the action: likely overheard talk, at most a question.
        too_long = len(rest.split()) > settings.max_target_words
        if top.confidence >= settings.min_confidence and not too_long:
            result.status = "command"
            result.entity = top.entity
            result.targets = resolve(top.entity)
        elif (top.confidence >= settings.clarify_confidence
              and len(rest.split()) <= 2 * settings.max_target_words):
            result.status = "clarify"
            result.candidates = [
                c for c in ranked[: settings.max_candidates]
                if c.confidence >= settings.clarify_confidence
            ]

    def correct(self, text: str) -> Correction:
        result = Correction(raw=text)
        norm = normalize(text)
        if not norm:
            return result

        # Extract brightness before the rest is read as the target.
        match = _PERCENT.search(norm)
        if match:
            result.value = min(100, int(match.group(1)))
            norm = _PERCENT.sub(" ", norm).strip()

        result.action, rest = self._split_action(norm)
        if result.action is None:
            result.value = None
            return result

        if result.value is not None:
            result.action = "set_brightness"

        if rest:
            self._decide(result, rest)
        return result
