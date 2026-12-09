"""Runtime configuration for Agentic Painter."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

CANVAS_WIDTH = 200
CANVAS_HEIGHT = 200
MAX_ROUNDS = 30

PROJECT_ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


@dataclass(frozen=True)
class Config:
    api_key: str = field(repr=False)
    api_base: str
    model_id: str
    canvas_width: int = CANVAS_WIDTH
    canvas_height: int = CANVAS_HEIGHT
    max_rounds: int = MAX_ROUNDS


def load_config(env_file: Path = PROJECT_ENV_FILE) -> Config:
    """Load runtime settings, giving process variables priority over the dotenv file."""
    settings = {**dotenv_values(env_file), **os.environ}
    api_key = (settings.get("LEHMUS_API_KEY") or "").strip()
    if not api_key or api_key == "your_api_key_here":
        raise ValueError("Set LEHMUS_API_KEY to a valid Lehmus API key.")

    return Config(
        api_key=api_key,
        api_base=settings.get("LEHMUS_API_BASE") or "https://api.lehmus-ai.oulu.fi/v1",
        model_id=settings.get("LEHMUS_MODEL_ID") or "jwwqblcgkizlhxjjbkcp",
    )
