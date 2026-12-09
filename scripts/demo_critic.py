"""Evaluate three canvas images in independent live ADK Critic sessions."""

import asyncio
import logging
from pathlib import Path
from time import perf_counter

import litellm
from google.genai import types
from pydantic import ValidationError

from scripts.demo_painter import DEFAULT_SUBJECT
from scripts.smoke_test_model import report_error
from src.canvas import Canvas
from src.config import Config, load_config
from src.critic import CriticFeedback, create_critic
from src.execution import run_agent
from src.model import create_model

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "outputs" / "critic_demo"
PAINTER_IMAGE = ROOT / "outputs" / "painter_vision" / "house.png"


def incomplete_canvas() -> Canvas:
    canvas = Canvas()
    canvas.fill_background("#87CEEB")
    canvas.draw_rectangle(0, 120, 199, 199, "#228B22")
    canvas.draw_rectangle(60, 80, 140, 140, "#F5F5DC")
    canvas.draw_polygon([[50, 80], [100, 40], [150, 80]], "#B22222")
    return canvas


async def evaluate(config: Config, name: str, canvas: Canvas) -> bool:
    before = canvas.to_png_bytes()
    canvas.save_png(OUTPUT / f"{name}.png")
    prompt = types.Content(role="user", parts=[types.Part.from_text(text=DEFAULT_SUBJECT)])
    started = perf_counter()
    try:
        result = await run_agent(create_critic(canvas, model=create_model(config)), prompt)
        feedback = CriticFeedback.model_validate_json(result.text)
    except ValidationError as error:
        # Keep provider text out of diagnostics, including invalid input values.
        locations = ", ".join(item["type"] for item in error.errors(include_input=False))
        print(f"{name}: invalid Critic feedback ({locations}).")
        return False
    except Exception as error:
        print(f"{name}: {report_error(error, name)}")
        return False

    unchanged = canvas.to_png_bytes() == before and not result.calls and not result.responses
    output = feedback.model_dump_json(indent=2)
    if config.api_key in str(feedback.model_dump()):
        print(f"{name}: feedback suppressed because it contained a credential.")
        return False
    (OUTPUT / f"{name}.json").write_text(output + "\n", encoding="utf-8")
    print(f"{name}: {perf_counter() - started:.1f} s, unchanged canvas: {unchanged}")
    print(output)
    return unchanged


async def run_experiments(config: Config) -> int:
    try:
        painter = Canvas.from_png(PAINTER_IMAGE)
    except (OSError, ValueError):
        print(f"Could not load a valid RGB canvas from {PAINTER_IMAGE}.")
        return 1
    results = []
    for name, canvas in (
        ("blank", Canvas()),
        ("incomplete", incomplete_canvas()),
        ("painter", painter),
    ):
        results.append(await evaluate(config, name, canvas))
    return 0 if all(results) else 1


def main() -> int:
    logging.disable(logging.CRITICAL)
    litellm.suppress_debug_info = True
    try:
        config = load_config()
    except ValueError as error:
        print(f"Configuration error: {error}")
        return 1
    return asyncio.run(run_experiments(config))


if __name__ == "__main__":
    raise SystemExit(main())
