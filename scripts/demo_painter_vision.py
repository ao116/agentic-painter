"""Run live visual recognition and editing experiments with the Painter."""

import argparse
import asyncio
import logging
import re
from collections import Counter
from io import BytesIO
from pathlib import Path
from time import perf_counter

import litellm
from google.adk.agents.callback_context import CallbackContext
from google.adk.agents.run_config import RunConfig
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from PIL import Image

from scripts.demo_painter import MAX_MODEL_CALLS
from scripts.smoke_test_model import report_error, verify_vision
from src.canvas import Canvas
from src.config import Config, load_config
from src.execution import AgentModelCallLimitExceeded, AgentResult, run_agent
from src.model import create_model
from src.painter import create_painter

OUTPUT = Path(__file__).resolve().parents[1] / "outputs" / "painter_vision"
RECOGNITION_PROMPT = (
    "Describe the visible shapes in the current canvas, including their colors and "
    "approximate positions. Do not modify the canvas."
)
EDIT_PROMPT = "Change the blue shape to green while preserving the other objects and the background."


def make_fixture() -> Canvas:
    canvas = Canvas()
    canvas.draw_ellipse(25, 30, 75, 80, "#FF0000")
    canvas.draw_rectangle(120, 115, 169, 164, "#0000FF")
    return canvas


async def experiment(config: Config, canvas: Canvas, name: str, prompt: str) -> AgentResult | None:
    start = perf_counter()
    completed = True
    model_calls = 0

    def count_response(callback_context: CallbackContext, llm_response: LlmResponse) -> None:
        nonlocal model_calls
        model_calls += 1

    try:
        painter = create_painter(canvas, model=create_model(config))
        painter.after_model_callback = count_response
        result = await run_agent(
            painter,
            types.Content(role="user", parts=[types.Part.from_text(text=prompt)]),
            run_config=RunConfig(max_llm_calls=MAX_MODEL_CALLS),
        )
    except AgentModelCallLimitExceeded as error:
        result = error.result
        completed = False
        print(f"{name}: stopped at the ADK limit of {MAX_MODEL_CALLS} model calls.")
    except Exception as error:
        print(f"{name}: {report_error(error, name)}")
        return None
    summary = result.text.replace(config.api_key, "[redacted]")
    summary = re.sub(r"(?im)^.*authorization.*$", "[redacted]", summary)
    responses = {
        (response.id, response.name): (response.response or {}).get("success")
        for response in result.responses
        if response.id
    }
    outcomes = Counter(responses.get((call.id, call.name)) for call in result.calls)
    print(f"{name} response: {summary or '(no final text)'}")
    print(f"{name}: {model_calls} model responses, {len(result.calls)} tool calls, "
          f"{outcomes[True]} successful, "
          f"{outcomes[False]} failed, {outcomes[None]} unconfirmed "
          f"({perf_counter() - start:.1f} s).")
    return result if completed else None


def compare_pixels(before: bytes, after: bytes) -> bool:
    with Image.open(BytesIO(before)) as original, Image.open(BytesIO(after)) as edited:
        if (edited.format, edited.mode, edited.size) != ("PNG", "RGB", (200, 200)):
            print("Edited canvas failed PNG format, mode, or size validation.")
            return False
        groups: dict[tuple[int, ...], Counter[tuple[int, ...]]] = {}
        old_pixels = original.tobytes()
        new_pixels = edited.tobytes()
        for index in range(0, len(old_pixels), 3):
            old = tuple(old_pixels[index:index + 3])
            new = tuple(new_pixels[index:index + 3])
            groups.setdefault(old, Counter())[new] += 1
    square = groups[(0, 0, 255)]
    green = sum(count for (r, g, b), count in square.items() if g > max(r, b))
    red = groups[(255, 0, 0)]
    white = groups[(255, 255, 255)]
    changed_red = red.total() - red[(255, 0, 0)]
    changed_white = white.total() - white[(255, 255, 255)]
    print(f"Pixels: {green}/{square.total()} original blue pixels became green, "
          f"{changed_red}/{red.total()} red pixels changed, "
          f"{changed_white}/{white.total()} white pixels changed.")
    return green == square.total() and changed_red == 0 and changed_white == 0


async def run_experiments(config: Config, output: Path = OUTPUT) -> int:
    canvas = make_fixture()
    before = canvas.to_png_bytes()
    canvas.save_png(output / "before.png")
    recognition = await experiment(config, canvas, "recognition", RECOGNITION_PROMPT)
    recognized = (
        recognition is not None
        and not recognition.calls
        and not recognition.responses
        and canvas.to_png_bytes() == before
        and not verify_vision(recognition)
    )
    print(f"Recognition and canvas preservation: {'PASS' if recognized else 'FAIL'}.")

    canvas = make_fixture()
    edit = await experiment(config, canvas, "edit", EDIT_PROMPT)
    canvas.save_png(output / "after.png")
    exact = compare_pixels(before, canvas.to_png_bytes())
    changed = edit is not None and edit.text and edit.calls and any(
        (response.response or {}).get("success") is True for response in edit.responses
    )
    print(f"Exact model-driven edit: {'PASS' if exact and changed else 'FAIL'}.")
    print(f"Saved experiment images to {output}")
    return 0 if recognized and exact and changed else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    litellm.suppress_debug_info = True
    try:
        config = load_config()
    except ValueError as error:
        print(f"Configuration error: {error}")
        return 1
    return asyncio.run(run_experiments(config, args.output_dir))


if __name__ == "__main__":
    raise SystemExit(main())
