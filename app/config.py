"""Central configuration.

All values come from environment variables or a local .env file. The
defaults let the service start without any configuration.
"""

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Runtime
    port: int = 8000
    log_level: str = "INFO"

    # Which correction implementation is active. Only "rules" exists so
    # far; a local model backend (predict_proba) will be added here.
    corrector_backend: Literal["rules"] = "rules"

    # At or above this confidence the command is executed directly.
    min_confidence: float = 0.6

    # Between clarify_confidence and min_confidence the service asks
    # back instead of guessing. Below it the input counts as noise.
    clarify_confidence: float = 0.35

    # How many candidates a clarification offers.
    max_candidates: int = 3

    # "bedroom 1" and "bedroom 2" are different lamps although the words
    # are nearly identical. When the numbers disagree the match is cut
    # down by this factor, which pushes it into the clarify range.
    index_mismatch_penalty: float = 0.45
    phonetic_weight: float = 0.9
    phonetic_min_length: int = 3
    # A spoken word that matches nothing in the alias cuts the score.
    unknown_word_penalty: float = 0.5

    # A device name is short. More words after the action usually means a
    # fragment of a conversation, not a command: then only ask, never switch.
    max_target_words: int = 4


settings = Settings()
