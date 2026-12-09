"""Fixed-round Painter–Critic orchestration using ADK session state."""

from google.adk.agents import LoopAgent
from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.agents.run_config import RunConfig
from google.adk.models.base_llm import BaseLlm
from google.genai import types
from pydantic import ValidationError

from .canvas import Canvas
from .config import MAX_ROUNDS
from .critic import CRITIC_INSTRUCTION, CriticFeedback, create_critic
from .execution import AgentExecutionError, AgentResult, run_agent
from .painter import PAINTER_INSTRUCTION, create_painter

SUBJECT = "subject"
CRITIC_FEEDBACK = "critic_feedback"
PAINTER_SUMMARY = "painter_summary"
DEMO_MODEL_CALLS = 50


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
    return f"{CRITIC_INSTRUCTION}\nOriginal artwork requirements:\n{context.state[SUBJECT]}"


def create_workflow(
    canvas: Canvas,
    max_iterations: int = 2,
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
    critic = create_critic(canvas, model=critic_model)
    critic.instruction = _critic_instruction
    critic.output_key = CRITIC_FEEDBACK
    for agent in (painter, critic):
        agent.disallow_transfer_to_parent = True
        agent.disallow_transfer_to_peers = True
        agent.include_contents = "none"

    return LoopAgent(
        name="PainterCritic", sub_agents=[painter, critic], max_iterations=max_iterations
    )


async def run_workflow(
    workflow: LoopAgent, subject: str, *, max_model_calls: int = DEMO_MODEL_CALLS
) -> AgentResult:
    """Run the entire workflow once and verify the completed ADK state updates."""
    if not subject.strip():
        raise ValueError("The artwork subject must be nonempty.")
    if type(max_model_calls) is not int or max_model_calls < 1:
        raise ValueError("max_model_calls must be a positive integer.")
    try:
        result = await run_agent(
            workflow,
            types.Content(role="user", parts=[types.Part.from_text(text=subject)]),
            run_config=RunConfig(max_llm_calls=max_model_calls),
            initial_state={SUBJECT: subject, CRITIC_FEEDBACK: None, PAINTER_SUMMARY: ""},
        )
    except ValidationError:
        raise AgentExecutionError("ADK rejected malformed structured Critic feedback.") from None

    completed = []
    for event in result.events:
        if PAINTER_SUMMARY in event.actions.state_delta:
            completed.append(event.author)
        if CRITIC_FEEDBACK in event.actions.state_delta:
            validate_feedback(event.actions.state_delta[CRITIC_FEEDBACK])
            completed.append(event.author)
    expected = ["Painter", "Critic"] * workflow.max_iterations
    if completed != expected:
        raise AgentExecutionError("ADK did not complete the configured Painter and Critic turns.")
    validate_feedback(result.state.get(CRITIC_FEEDBACK))
    return result
