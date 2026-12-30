"""Reads settings from the .env file."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from .errors import ConfigError

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PLACEHOLDER_KEYS = {"paste_your_key_here", "hf_your_token_here"}


@dataclass(frozen=True)
class Config:
    base_url: str
    model: str
    api_key: str
    reasoning_effort: str = ""
    max_attempts: int = 3
    max_tokens: int = 4000
    timeout_seconds: int = 180


def load_env() -> None:
    # utf-8-sig also accepts the invisible BOM that Windows Notepad can add.
    load_dotenv(PROJECT_ROOT / ".env", encoding="utf-8-sig")


def output_dir() -> Path:
    # A relative OUTPUT_DIR is taken from the project folder, not the shell's folder.
    return PROJECT_ROOT / os.getenv("OUTPUT_DIR", "output")


def load_config() -> Config:
    return Config(
        base_url=_required("LLM_BASE_URL").rstrip("/"),
        model=_required("LLM_MODEL"),
        api_key=_required("LLM_API_KEY"),
        reasoning_effort=os.getenv("LLM_REASONING_EFFORT", "").strip(),
        max_attempts=_positive_int("LLM_MAX_ATTEMPTS", 3),
        max_tokens=_positive_int("LLM_MAX_TOKENS", 4000),
        timeout_seconds=_positive_int("LLM_TIMEOUT_SECONDS", 180),
    )


def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value or value in PLACEHOLDER_KEYS:
        raise ConfigError(f"{name} is not set. Copy .env.example to .env and fill it in.")
    return value


def _positive_int(name: str, default: int) -> int:
    raw = os.getenv(name, str(default)).strip()
    if not raw.isdigit() or int(raw) < 1:
        raise ConfigError(f"{name} must be a whole number above 0, not '{raw}'.")
    return int(raw)
