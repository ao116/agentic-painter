"""Run a bounded Painter–Critic workflow against Lehmus."""

import argparse
import asyncio
import json
import logging
import re
from collections import Counter
from pathlib import Path

import litellm
from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest

from src.canvas import Canvas
from src.config import MAX_ROUNDS, Config, load_config
from src.model import create_model
from src.workflow import (
    CRITIC_FEEDBACK,
    PAINTER_SUMMARY,
    create_workflow,
    run_workflow,
    validate_feedback,
)

DEFAULT_SUBJECT = (
    "Draw a small wooden cabin in a Finnish winter landscape at night, surrounded "
    "by snow and pine trees, under a dark blue sky with green northern lights "
    "and warm yellow light coming from the cabin windows."
)
OUTPUT = Path(__file__).resolve().parents[1] / "outputs" / "termination_demo"


async def demonstrate(
    config: Config, subject: str, max_rounds: int, max_model_calls: int | None, output: Path,
    *, round_snapshots: bool = False,
) -> int:
    if not subject.strip():
        print("The artwork subject must be nonempty.")
        return 1
    canvas = Canvas()
    workflow = create_workflow(
        canvas, max_iterations=max_rounds, painter_model=create_model(config), critic_model=create_model(config)
    )
    observed: list[tuple[str, bytes, bool]] = []
    painter_snapshots: list[bytes] = []
    critiques_json = []

    def observe_painter_end(callback_context: CallbackContext) -> None:
        painter_snapshots.append(canvas.to_png_bytes())

    if round_snapshots:
        painter = workflow.sub_agents[0]
        painter.after_agent_callback = [
            *painter.canonical_after_agent_callbacks, observe_painter_end
        ]

    def observe_request(callback_context: CallbackContext, llm_request: LlmRequest) -> None:
        name = callback_context.agent_name
        if observed and observed[-1][0] == name:
            return
        snapshot = llm_request.contents[-1].parts[-1].inline_data.data
        feedback = callback_context.state.get(CRITIC_FEEDBACK)
        has_feedback = feedback is not None and (
            validate_feedback(feedback).model_dump_json()
            in str(llm_request.config.system_instruction)
        )
        observed.append((name, snapshot, has_feedback))

    for agent in workflow.sub_agents:
        agent.before_model_callback = [*agent.canonical_before_model_callbacks, observe_request]

    result = await run_workflow(workflow, subject, max_model_calls=max_model_calls)

    def safe(text: str) -> str:
        return re.sub(r"(?im)^.*authorization.*$", "[redacted]", text.replace(config.api_key, "[redacted]"))

    print("Agent turns started: " + (" → ".join(result.started_turns) or "(none)"))
    summaries = critiques = 0
    for event in result.events:
        state = event.actions.state_delta
        if PAINTER_SUMMARY in state:
            summaries += 1
            print(f"Painter {summaries}: {safe(state[PAINTER_SUMMARY])}")
        if CRITIC_FEEDBACK in state:
            critiques += 1
            feedback = validate_feedback(state[CRITIC_FEEDBACK])
            feedback_data = feedback.model_dump()
            for field in ("strengths", "issues", "suggestions"):
                feedback_data[field] = [safe(text) for text in feedback_data[field]]
            feedback_data["reason"] = safe(feedback_data["reason"])
            critiques_json.append(feedback_data)
            print(f"Critic {critiques}: {json.dumps(feedback_data, indent=2)}")

    responses = {
        (response.id, response.name): response.response or {}
        for response in result.responses
        if response.id
    }
    outcomes = Counter(responses.get((call.id, call.name), {}).get("success") for call in result.calls)
    failures = Counter(
        safe(str(data.get("error", "Drawing tool returned an error.")))
        for data in responses.values() if data.get("success") is False
    )
    for reason, count in failures.most_common():
        print(f"Drawing failures ({count}): {reason}")
    print(f"Tool calls: {len(result.calls)} total, {outcomes[True]} successful, "
          f"{outcomes[False]} failed, {outcomes[None]} unconfirmed.")
    drawing_tools = {tool.__name__ for tool in workflow.sub_agents[0].tools}
    types = Counter(
        call.name if call.name in drawing_tools else "unrecognized" for call in result.calls
    )
    print("Tool types: " + json.dumps(types, sort_keys=True))
    print(f"Termination: {result.termination_reason}.")
    budget_label = "disabled" if result.max_model_calls is None else str(result.max_model_calls)
    print(f"Completed {result.completed_rounds}/{result.max_rounds} rounds with "
          f"{result.completed_painter_turns} Painter and {result.completed_critic_turns} Critic "
          f"turns in {result.duration_seconds:.1f} s (model-call budget: {budget_label}).")
    print(f"Partial round: {result.partial_round}.")
    if result.error:
        print(result.error)

    if len(observed) >= 3 and [name for name, _, _ in observed[:3]] == ["Painter", "Critic", "Painter"]:
        first_png, second_input = observed[1][1], observed[2][1]
        print(f"Painter 2 received Critic 1 feedback: {observed[2][2]}.")
        print(f"Painter 2 received the round 1 canvas: {first_png == second_input}.")
        if not round_snapshots:
            diagnostics = output.parent / "diagnostics"
            diagnostics.mkdir(parents=True, exist_ok=True)
            (diagnostics / f"{output.stem}_after_first_painter.png").write_bytes(first_png)
    if round_snapshots:
        diagnostics = output.parent / "diagnostics"
        diagnostics.mkdir(parents=True, exist_ok=True)
        for index, png in enumerate(painter_snapshots[:result.completed_painter_turns], start=1):
            (diagnostics / f"painter-turn-{index:02}.png").write_bytes(png)
        (diagnostics / "critic-feedback.json").write_text(
            json.dumps(critiques_json, indent=2) + "\n", encoding="utf-8"
        )
    canvas.save_png(output)
    print(f"Saved {'final' if result.succeeded else 'current'} artwork to {output}")
    return 0 if result.succeeded else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--subject", default=DEFAULT_SUBJECT)
    parser.add_argument("--max-rounds", type=int, default=5, choices=range(1, MAX_ROUNDS + 1))
    parser.add_argument(
        "--max-model-calls", type=int,
        help="Optional invocation-wide model-call limit (disabled by default).",
    )
    parser.add_argument("--output", type=Path, default=OUTPUT / "winter.png")
    parser.add_argument("--round-snapshots", action="store_true", help="Save per-turn diagnostic PNGs and critiques.")
    args = parser.parse_args()
    if args.max_model_calls is not None and args.max_model_calls < 1:
        parser.error("--max-model-calls must be positive")
    logging.disable(logging.CRITICAL)
    litellm.suppress_debug_info = True
    try:
        config = load_config()
    except ValueError as error:
        print(f"Configuration error: {error}")
        return 1
    return asyncio.run(demonstrate(
        config, args.subject, args.max_rounds, args.max_model_calls, args.output,
        round_snapshots=args.round_snapshots,
    ))


if __name__ == "__main__":
    raise SystemExit(main())
