"""Run an ADK agent once in an independent in-memory session."""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from google.adk.agents import BaseAgent
from google.adk.agents.invocation_context import LlmCallsLimitExceededError
from google.adk.agents.run_config import RunConfig
from google.adk.events import Event
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types


@dataclass
class AgentResult:
    text: str = ""
    calls: list[types.FunctionCall] = field(default_factory=list)
    responses: list[types.FunctionResponse] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)
    state: dict[str, Any] = field(default_factory=dict)


class AgentExecutionError(RuntimeError):
    """ADK reported an unsuccessful invocation."""


class AgentModelCallLimitExceeded(LlmCallsLimitExceededError):
    """The ADK limit interrupted a run with these observed events."""

    def __init__(self, result: AgentResult) -> None:
        super().__init__("ADK model-call limit exceeded.")
        self.result = result


async def run_agent(
    agent: BaseAgent,
    message: types.Content,
    *,
    run_config: RunConfig | None = None,
    initial_state: dict[str, Any] | None = None,
    result: AgentResult | None = None,
    on_event: Callable[[Event], None] | None = None,
) -> AgentResult:
    sessions = InMemorySessionService()
    app_name = "agentic_painter"
    user_id = "smoke_test"
    session = await sessions.create_session(
        app_name=app_name, user_id=user_id, state=initial_state
    )
    result = result if result is not None else AgentResult()
    error_code = None

    try:
        async with Runner(agent=agent, app_name=app_name, session_service=sessions) as runner:
            try:
                async for event in runner.run_async(
                    user_id=user_id, session_id=session.id, new_message=message, run_config=run_config,
                ):
                    result.events.append(event)
                    if on_event is not None:
                        on_event(event)
                    if event.error_code:
                        error_code = event.error_code
                        continue
                    result.calls.extend(event.get_function_calls())
                    result.responses.extend(event.get_function_responses())
                    if event.author != "user" and event.is_final_response() and event.content:
                        text = "\n".join(
                            part.text
                            for part in event.content.parts or []
                            if part.text and not part.thought
                        ).strip()
                        if text:
                            result.text = text
            finally:
                stored = await sessions.get_session(
                    app_name=app_name, user_id=user_id, session_id=session.id
                )
                if stored is not None:
                    result.state = stored.state

    except LlmCallsLimitExceededError:
        raise AgentModelCallLimitExceeded(result) from None

    if error_code == LlmCallsLimitExceededError.__name__:
        raise AgentModelCallLimitExceeded(result)
    if error_code:
        raise AgentExecutionError("ADK reported a model response error.")
    return result
