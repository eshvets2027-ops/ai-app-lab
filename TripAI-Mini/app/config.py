from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=False)


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str
    gemini_model: str
    gemini_timeout_seconds: int


def get_settings() -> Settings:
    timeout = os.getenv("GEMINI_TIMEOUT_SECONDS", "40")
    try:
        timeout_seconds = max(5, min(120, int(timeout)))
    except ValueError:
        timeout_seconds = 40

    return Settings(
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite").strip(),
        gemini_timeout_seconds=timeout_seconds,
    )


settings = get_settings()
