"""Runtime configuration for Agentic Painter."""

import math
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

CANVAS_WIDTH = 200
CANVAS_HEIGHT = 200
MAX_ROUNDS = 30

PROJECT_ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


@dataclass(frozen=True)
class NetworkConfig:
    connect_timeout: float = 15
    read_timeout: float = 120
    write_timeout: float = 30
    pool_timeout: float = 15
    max_http_retries: int = 2
    request_deadline: float = 360

    @classmethod
    def from_settings(cls, settings: dict[str, str | None]) -> "NetworkConfig":
        values = {}
        for name in (
            "connect_timeout", "read_timeout", "write_timeout", "pool_timeout",
            "max_http_retries", "request_deadline",
        ):
            key = f"LEHMUS_{name.upper()}"
            raw = settings.get(key)
            if raw is None:
                continue
            try:
                value = int(raw) if name == "max_http_retries" else float(raw)
                if name == "max_http_retries":
                    if value < 0:
                        raise ValueError
                elif not math.isfinite(value) or value <= 0:
                    raise ValueError
            except ValueError:
                expected = "a nonnegative integer" if name == "max_http_retries" else "positive finite seconds"
                raise ValueError(f"{key} must be {expected}.") from None
            values[name] = value
        return cls(**values)


@dataclass(frozen=True)
class Config:
    api_key: str = field(repr=False)
    api_base: str
    model_id: str
    canvas_width: int = CANVAS_WIDTH
    canvas_height: int = CANVAS_HEIGHT
    max_rounds: int = MAX_ROUNDS
    network: NetworkConfig = field(default_factory=NetworkConfig)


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
        network=NetworkConfig.from_settings(settings),
    )
