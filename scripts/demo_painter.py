"""Draw a subject with the live ADK Painter and save the resulting PNG."""

import argparse
import asyncio
import logging
import re
from collections import Counter
from pathlib import Path
from time import perf_counter

import litellm
from google.adk.agents.invocation_context import LlmCallsLimitExceededError
from google.adk.agents.run_config import RunConfig
from google.genai import types

from src.canvas import Canvas
from src.config import Config, load_config
from src.execution import run_agent
from src.model import create_model
from src.painter import create_painter

DEFAULT_SUBJECT = (
    "Draw a small house with a red roof, two windows and a door, surrounded by "
    "green grass under a blue sky with a yellow sun."
)
DEFAULT_OUTPUT = (
    Path(__file__).resolve().parents[1] / "outputs" / "painter_demo" / "painter.png"
)
MAX_MODEL_CALLS = 24


async def draw_subject(config: Config, subject: str, output: Path) -> int:
    canvas = Canvas()
    blank = canvas.to_png_bytes()
    start = perf_counter()
    try:
        painter = create_painter(canvas, model=create_model(config))
        result = await run_agent(
            painter,
            types.Content(role="user", parts=[types.Part.from_text(text=subject)]),
            run_config=RunConfig(max_llm_calls=MAX_MODEL_CALLS),
        )
    except LlmCallsLimitExceededError:
        print(f"Painter stopped at the ADK limit of {MAX_MODEL_CALLS} model calls.")
        return 1
    except (TimeoutError, litellm.APIConnectionError, litellm.Timeout):
        print("Painter could not connect to Lehmus. Check the university network or VPN.")
        return 1
    except Exception as error:
        status = getattr(error, "status_code", None)
        if isinstance(status, int):
            print(f"Painter request failed (HTTP {status}). Check Lehmus configuration and access.")
        else:
            print("Painter invocation failed in ADK.")
        return 1

    tool_names = {tool.__name__ for tool in painter.tools}
    responses = {
        (response.id, response.name): response.response or {}
        for response in result.responses
        if response.id
    }
    by_tool: dict[str, Counter[str]] = {}
    totals: Counter[str] = Counter()
    for call in result.calls:
        label = call.name if call.name in tool_names else "unrecognized tool"
        succeeded_flag = responses.get((call.id, call.name), {}).get("success")
        if succeeded_flag is True:
            outcome = "successful"
        elif succeeded_flag is False:
            outcome = "failed"
        else:
            outcome = "unconfirmed"
        by_tool.setdefault(label, Counter())[outcome] += 1
        totals[outcome] += 1

    summary = result.text.replace(config.api_key, "[redacted]")
    summary = re.sub(r"(?im)^.*authorization.*$", "[redacted]", summary)
    print(f"Painter response: {summary or '(no final text)'}")
    print(f"Execution time: {perf_counter() - start:.1f} s.")
    succeeded = totals["successful"]
    print(f"Tool calls: {len(result.calls)} total, {succeeded} successful, "
          f"{totals['failed']} failed, {totals['unconfirmed']} unconfirmed.")
    failures = Counter(
        str(data.get("error", "Drawing tool returned an error."))
        for data in responses.values() if data.get("success") is False
    )
    for reason, count in failures.most_common():
        sanitized = re.sub(r"(?im)^.*authorization.*$", "[redacted]", reason.replace(config.api_key, "[redacted]"))
        print(f"Drawing failures ({count}): {sanitized}")
    for name, counts in sorted(by_tool.items()):
        print(f"  {name}: {counts['successful']} successful, "
              f"{counts['failed']} failed, {counts['unconfirmed']} unconfirmed.")

    if not succeeded or canvas.to_png_bytes() == blank:
        print("Painter did not produce a non-blank drawing through successful tool calls.")
        return 1
    if not result.text:
        print("Painter did not provide a final response.")
        return 1
    try:
        canvas.save_png(output)
    except OSError:
        print("Could not save the Painter PNG. Check the output path and permissions.")
        return 1
    print(f"Saved drawing to {output}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--subject", default=DEFAULT_SUBJECT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    litellm.suppress_debug_info = True
    try:
        config = load_config()
    except ValueError as error:
        print(f"Configuration error: {error}")
        return 1
    return asyncio.run(draw_subject(config, args.subject, args.output))


if __name__ == "__main__":
    raise SystemExit(main())
