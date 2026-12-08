"""Entry point. Wires the application together, contains no logic."""

import logging

from fastapi import FastAPI

from app.api.routes import router
from app.config import settings

logging.basicConfig(level=settings.log_level)

app = FastAPI(
    title="metis",
    description="Local voice assistant: corrects noisy transcripts into smart home commands.",
    version="0.2.0",
)
app.include_router(router)
