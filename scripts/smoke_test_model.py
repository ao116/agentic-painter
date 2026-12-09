"""Run explicitly selected live capability checks through ADK."""

import argparse
import asyncio
import logging
import re
from collections.abc import Callable
from pathlib import Path

import litellm
from google.adk.agents import LlmAgent
from google.genai import types
from PIL import Image, ImageDraw

from src.config import Config, load_config
from src.execution import AgentExecutionError, AgentResult, run_agent
from src.model import create_model

OUTPUT_IMAGE = (
    Path(__file__).resolve().parents[1] / "outputs" / "smoke_tests" / "sample.png"
)
VISION_PROMPT = (
    "Identify the visible shapes in this image. For each shape, describe its "
    "color and approximate position."
)


def multiply(a: int, b: int) -> int:
    """Multiply two integers."""
    return a * b


def make_vision_message(path: Path) -> types.Content:
    path.parent.mkdir(parents=True, exist_ok=True)
    with Image.new("RGB", (200, 200), "white") as image:
        draw = ImageDraw.Draw(image)
        draw.ellipse((20, 20, 80, 80), fill="red")
        draw.rectangle((120, 120, 179, 179), fill="blue")
        image.save(path, format="PNG")
    return types.Content(
        role="user",
        parts=[
            types.Part.from_bytes(data=path.read_bytes(), mime_type="image/png"),
            types.Part.from_text(text=VISION_PROMPT),
        ],
    )


def verify_text(result: AgentResult) -> str:
    if result.text.strip().casefold() != "helsinki":
        return "Expected the one-word answer Helsinki."
    return ""


def verify_tool(result: AgentResult) -> str:
    if len(result.calls) != 1 or len(result.responses) != 1:
        return "Expected one function call and one tool response from ADK."
    call, response = result.calls[0], result.responses[0]
    if call.name != "multiply" or call.args != {"a": 17, "b": 23}:
        return "Expected a call to multiply with a=17 and b=23."
    if response.name != "multiply" or response.id != call.id:
        return "ADK did not return a response for the multiply call."
    if (response.response or {}).get("result") != 391:
        return "Expected the multiply tool to return 391."
    if not re.search(r"\b391\b", result.text):
        return "Expected a final agent response containing 391."
    return ""


def verify_vision(result: AgentResult) -> str:
    descriptions = re.split(
        r"[.;\n]+|\band\b(?=[^.;\n]*\b(?:circle|square)\b)", result.text.lower()
    )
    for shape, color, location in (
        ("circle", "red", r"\b(?:top|upper)[\s-]+left\b"),
        ("square", "blue", r"\b(?:bottom|lower)[\s-]+right\b"),
    ):
        if not any(
            re.search(rf"\b{shape}\b", description)
            and re.search(rf"\b{color}\b", description)
            and re.search(location, description)
            for description in descriptions
        ):
            return (
                f"Could not verify the position and color of the {color} {shape}. "
                "Compare the response above with the saved PNG."
            )
    return ""


def report_error(error: Exception, capability: str) -> str:
    """Describe failures without printing raw provider data or headers."""
    if isinstance(error, (TimeoutError, litellm.APIConnectionError, litellm.Timeout)):
        return "Connection failed or timed out. Check the university network or VPN."
    status = getattr(error, "status_code", None)
    if status in (401, 403):
        return f"Authentication or access denied (HTTP {status}). Check your key and network access."
    if status == 404:
        return "Model or endpoint unavailable (HTTP 404). Check LEHMUS_MODEL_ID and LEHMUS_API_BASE."
    if status in (400, 415, 422):
        return f"Endpoint rejected the {capability} request (HTTP {status}). Check model and payload compatibility."
    if isinstance(error, AgentExecutionError):
        return str(error)
    if isinstance(error, OSError):
        return "Could not read or write the local smoke-test image."
    if isinstance(status, int):
        return f"Endpoint request failed (HTTP {status})."
    return f"The {capability} check failed inside the ADK integration."


async def run_check(capability: str, config: Config) -> bool:
    verify: Callable[[AgentResult], str]
    try:
        model = create_model(config)
        if capability == "vision":
            message = make_vision_message(OUTPUT_IMAGE)
            agent = LlmAgent(name="vision_smoke", model=model)
            verify = verify_vision
        else:
            prompt = "What is the capital of Finland? Answer in one word."
            tools = []
            verify = verify_text
            if capability == "tool":
                prompt = "Use the multiply tool to calculate 17 multiplied by 23, then report the result."
                tools = [multiply]
                verify = verify_tool
            agent = LlmAgent(name=f"{capability}_smoke", model=model, tools=tools)
            message = types.Content(role="user", parts=[types.Part.from_text(text=prompt)])
        result = await run_agent(agent, message)
    except Exception as error:
        print(f"{capability}: FAIL — {report_error(error, capability)}")
        return False

    safe_text = result.text.replace(config.api_key, "[redacted]")
    safe_text = re.sub(r"(?im)^.*authorization.*$", "[redacted]", safe_text)
    print(f"{capability} response: {safe_text or '(no final text)'}")
    failure = verify(result)
    if failure:
        print(f"{capability}: FAIL — {failure}")
        return False
    if capability == "tool":
        print("tool events: multiply(a=17, b=23) -> 391")
    print(f"{capability}: PASS")
    return True


async def run_checks(selection: str, config: Config) -> int:
    capabilities = ("text", "tool", "vision") if selection == "all" else (selection,)
    results = [await run_check(capability, config) for capability in capabilities]
    return 0 if all(results) else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capability", choices=("text", "tool", "vision", "all"))
    args = parser.parse_args()
    # Provider diagnostic logs can contain request details.
    logging.disable(logging.CRITICAL)
    litellm.suppress_debug_info = True
    try:
        config = load_config()
    except ValueError as error:
        print(f"Configuration error: {error}")
        return 1
    return asyncio.run(run_checks(args.capability, config))


if __name__ == "__main__":
    raise SystemExit(main())
