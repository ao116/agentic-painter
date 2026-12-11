"""Native Painter–Critic orchestration and termination using ADK session state."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from time import perf_counter
from typing import Literal

from google.adk.agents import LoopAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.agents.run_config import RunConfig
from google.adk.events import Event
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.genai import types
from pydantic import ValidationError

from .canvas import Canvas
from .config import MAX_ROUNDS
from .critic import CRITIC_INSTRUCTION, CriticFeedback, create_critic
from .execution import AgentExecutionError, AgentModelCallLimitExceeded, AgentResult, run_agent
from .model import model_failure_message
from .painter import PAINTER_INSTRUCTION, create_painter
from .vision import create_canvas_vision_callback

SUBJECT = "subject"
CRITIC_FEEDBACK = "critic_feedback"
PAINTER_SUMMARY = "painter_summary"
PAINTER_COMPLETED = "workflow_painter_completed"
TURN_STARTED = "workflow_turn_started"
_PENDING_FEEDBACK = "critic_turn_feedback"


@dataclass
class WorkflowResult(AgentResult):
    """Observed completion, termination reason, and session state of one invocation."""

    termination_reason: Literal["critic_stop", "max_rounds", "model_call_limit", "error"] = "error"
    max_rounds: int = 0
    max_model_calls: int | None = None
    started_turns: list[str] = field(default_factory=list)
    completed_painter_turns: int = 0
    completed_critic_turns: int = 0
    completed_rounds: int = 0
    latest_feedback: CriticFeedback | None = None
    partial_round: bool = False
    duration_seconds: float = 0.0
    error: str | None = None
    interrupted: bool = False

    @property
    def succeeded(self) -> bool:
        return self.termination_reason in {"critic_stop", "max_rounds"}


def validate_feedback(value: object) -> CriticFeedback:
    """Validate the mapping stored by ADK for a Pydantic output schema."""
    try:
        return CriticFeedback.model_validate(value)
    except ValidationError:
        raise AgentExecutionError("Invalid Critic feedback in ADK session state.") from None


def _painter_instruction(context: ReadonlyContext) -> str:
    subject = context.state[SUBJECT]
    feedback = context.state.get(CRITIC_FEEDBACK)
    heading = f"{PAINTER_INSTRUCTION}\nOriginal artwork requirements:\n{subject}\n"
    if feedback is None:
        return heading + "\nThis is the initial turn. There is no previous Critic feedback. Draw the subject."
    validated = validate_feedback(feedback)
    return (
        heading + "\nLatest validated Critic feedback:\n" + validated.model_dump_json()
        + "\nInspect the current canvas and prioritize meaningful improvements from this feedback."
        "\nPreserve successful areas. If the Critic finds the artwork sufficient and no meaningful"
        " change is needed, leave it intact and give a concise final summary."
    )


def _critic_instruction(context: ReadonlyContext) -> str:
    instruction = f"{CRITIC_INSTRUCTION}\nOriginal artwork requirements:\n{context.state[SUBJECT]}"
    feedback = context.state.get(CRITIC_FEEDBACK)
    if feedback is not None:
        instruction += "\nPrevious Critic feedback:\n" + validate_feedback(feedback).model_dump_json()
    return instruction


def _before_painter(callback_context: CallbackContext) -> None:
    callback_context.state[TURN_STARTED] = callback_context.agent_name

def _after_painter(callback_context: CallbackContext) -> None:
    # A model's partial plan can accompany a tool call and update output_key.
    # The lifecycle event marks completion once per whole agent turn.
    callback_context.state[PAINTER_COMPLETED] = True


def _before_critic(callback_context: CallbackContext) -> None:
    callback_context.state[TURN_STARTED] = callback_context.agent_name
    callback_context.state[_PENDING_FEEDBACK] = None


def _after_critic(callback_context: CallbackContext) -> None:
    pending = callback_context.state.get(_PENDING_FEEDBACK)
    if pending is None:
        raise AgentExecutionError("Critic ended without fresh structured feedback.")
    feedback = validate_feedback(pending)
    # The state update makes ADK emit a lifecycle event even with no content.
    callback_context.state[CRITIC_FEEDBACK] = feedback.model_dump()
    if feedback.decision == "stop":
        callback_context.actions.escalate = True


def create_workflow(
    canvas: Canvas,
    max_iterations: int = MAX_ROUNDS,
    *,
    painter_model: BaseLlm | None = None,
    critic_model: BaseLlm | None = None,
) -> LoopAgent:
    """Build the native loop with two ordered agents sharing one canvas."""
    if type(max_iterations) is not int or not 1 <= max_iterations <= MAX_ROUNDS:
        raise ValueError(f"max_iterations must be an integer from 1 to {MAX_ROUNDS}.")

    painter = create_painter(canvas, model=painter_model)
    painter.instruction = _painter_instruction
    painter.output_key = PAINTER_SUMMARY
    painter.before_agent_callback = _before_painter
    painter.after_agent_callback = _after_painter
    critic = create_critic(canvas, model=critic_model)
    critic.instruction = _critic_instruction
    critic.output_key = _PENDING_FEEDBACK
    # Keep immutable request bytes local to this workflow, outside session events.
    previous_png: bytes | None = None
    evaluated_png: bytes | None = None

    def begin_evaluation(callback_context: CallbackContext) -> None:
        nonlocal previous_png, evaluated_png
        _before_critic(callback_context)
        evaluated_png = None
        if callback_context.state.get(CRITIC_FEEDBACK) is None:
            previous_png = None

    attach_canvas = create_canvas_vision_callback(
        canvas, previous_snapshot=lambda: previous_png
    )

    def attach_comparison(callback_context: CallbackContext, llm_request: LlmRequest) -> None:
        nonlocal evaluated_png
        attach_canvas(callback_context, llm_request)
        evaluated_png = llm_request.contents[-1].parts[-1].inline_data.data

    def complete_evaluation(callback_context: CallbackContext) -> None:
        nonlocal previous_png
        _after_critic(callback_context)
        # Promote only after the Critic publishes fresh, validated feedback.
        previous_png = evaluated_png

    critic.before_agent_callback = begin_evaluation
    critic.before_model_callback = attach_comparison
    critic.after_agent_callback = complete_evaluation
    for agent in (painter, critic):
        agent.disallow_transfer_to_parent = True
        agent.disallow_transfer_to_peers = True
        agent.include_contents = "none"

    return LoopAgent(
        name="PainterCritic", sub_agents=[painter, critic], max_iterations=max_iterations
    )


def _summarize_events(result: WorkflowResult) -> None:
    completed = []
    escalated = False
    for event in result.events:
        delta = event.actions.state_delta
        if TURN_STARTED in delta:
            result.started_turns.append(event.author)
        if event.author == "Painter" and PAINTER_COMPLETED in delta:
            result.completed_painter_turns += 1
            completed.append(event.author)
        if event.author == "Critic" and CRITIC_FEEDBACK in delta:
            result.latest_feedback = validate_feedback(delta[CRITIC_FEEDBACK])
            result.completed_critic_turns += 1
            completed.append(event.author)
            escalated = bool(event.actions.escalate)

    for index in range(0, len(completed) - 1, 2):
        if completed[index:index + 2] != ["Painter", "Critic"]:
            break
        result.completed_rounds += 1
    paired_turns = ["Painter", "Critic"] * result.completed_rounds
    result.partial_round = len(result.started_turns) > len(paired_turns)
    if result.error:
        return
    if completed != paired_turns or result.started_turns != paired_turns:
        result.error = "ADK ended with an incomplete or out-of-order agent turn."
    elif escalated and result.latest_feedback and result.latest_feedback.decision == "stop":
        result.termination_reason = "critic_stop"
    elif result.latest_feedback and result.latest_feedback.decision == "continue":
        if result.completed_rounds == result.max_rounds:
            result.termination_reason = "max_rounds"
        else:
            result.error = "ADK ended before reaching the configured round limit."
    else:
        result.error = "ADK ended without a confirmed Critic stop or round limit."


async def run_workflow(
    workflow: LoopAgent, subject: str, *, max_model_calls: int | None = None,
    on_event: Callable[[Event], None] | None = None,
) -> WorkflowResult:
    """Run once and report ADK's completed turns and actual termination reason."""
    if not subject.strip():
        raise ValueError("The artwork subject must be nonempty.")
    rounds = workflow.max_iterations
    if type(rounds) is not int or not 1 <= rounds <= MAX_ROUNDS:
        raise ValueError(f"max_iterations must be an integer from 1 to {MAX_ROUNDS}.")
    if max_model_calls is not None and (type(max_model_calls) is not int or max_model_calls < 1):
        raise ValueError("max_model_calls must be a positive integer.")

    result = WorkflowResult(max_rounds=rounds, max_model_calls=max_model_calls)
    started = perf_counter()
    try:
        await run_agent(
            workflow,
            types.Content(role="user", parts=[types.Part.from_text(text=subject)]),
            # Zero disables ADK enforcement and bypasses its environment-derived default.
            run_config=RunConfig(max_llm_calls=0 if max_model_calls is None else max_model_calls),
            initial_state={SUBJECT: subject, CRITIC_FEEDBACK: None, PAINTER_SUMMARY: ""},
            result=result,
            on_event=on_event,
        )
    except asyncio.CancelledError:
        if on_event is None:
            raise
        result.interrupted = True
        result.error = "Drawing interrupted."
    except AgentModelCallLimitExceeded:
        result.termination_reason = "model_call_limit"
        result.error = f"ADK exhausted the invocation-wide budget of {max_model_calls} model calls."
    except ValidationError:
        result.error = "ADK rejected malformed structured Critic feedback."
    except AgentExecutionError as error:
        result.error = str(error)
    except Exception as error:
        result.error = model_failure_message(error) or "Unexpected ADK workflow failure."
    result.duration_seconds = perf_counter() - started
    _summarize_events(result)
    return result
