"""Request and response schema of the HTTP API."""

from pydantic import BaseModel, Field

from app.corrector.base import Correction
from app.vocabulary import ENTITIES, resolve


def spoken_name(entity_id: str | None) -> str | None:
    """First alias of an entity: the name Metis uses when talking back."""
    if entity_id is None or entity_id not in ENTITIES:
        return entity_id
    return ENTITIES[entity_id]["aliases"][0]


class CorrectRequest(BaseModel):
    text: str = Field(
        ...,
        min_length=1,
        max_length=1000,
        description="Raw speech-to-text output",
    )


class CandidateOut(BaseModel):
    entity: str
    name: str
    confidence: float
    # Switchable devices behind the candidate, so a confirmed
    # clarification can be executed without a second lookup.
    targets: list[str]


class CorrectResponse(BaseModel):
    raw: str
    status: str
    is_command: bool
    action: str | None
    entity: str | None
    name: str | None
    value: int | None
    confidence: float
    targets: list[str]
    candidates: list[CandidateOut]
    backend: str

    @classmethod
    def from_correction(cls, c: Correction, backend: str) -> "CorrectResponse":
        return cls(
            raw=c.raw,
            status=c.status,
            is_command=c.is_command,
            action=c.action,
            entity=c.entity,
            name=spoken_name(c.entity),
            value=c.value,
            confidence=c.confidence,
            targets=c.targets,
            candidates=[
                CandidateOut(
                    entity=x.entity,
                    name=spoken_name(x.entity),
                    confidence=x.confidence,
                    targets=resolve(x.entity),
                )
                for x in c.candidates
            ],
            backend=backend,
        )
