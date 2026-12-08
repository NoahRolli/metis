"""HTTP endpoints. Thin layer: every decision lives in the corrector.

Privacy: only the result metadata is logged, never the raw transcript.
Transcripts can contain anything that was said in the flat.
"""

import logging

from fastapi import APIRouter

from app.api.schemas import CorrectRequest, CorrectResponse
from app.corrector.factory import build_corrector

logger = logging.getLogger("metis.api")

router = APIRouter()
corrector = build_corrector()


@router.get("/")
def root() -> dict:
    return {"service": "metis", "docs": "/docs", "endpoints": ["/health", "/correct"]}


@router.get("/health")
def health() -> dict:
    return {"status": "ok", "backend": corrector.name}


@router.post("/correct", response_model=CorrectResponse)
def correct(request: CorrectRequest) -> CorrectResponse:
    result = corrector.correct(request.text)
    logger.info(
        "correct status=%s entity=%s confidence=%.3f",
        result.status, result.entity, result.confidence,
    )
    return CorrectResponse.from_correction(result, corrector.name)
