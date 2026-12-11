import asyncio
import base64
import json
from io import BytesIO
from unittest.mock import AsyncMock, Mock, patch

import pytest
from google.adk.agents import LoopAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.models.lite_llm import LiteLlm
from google.adk.models.llm_request import LlmRequest
from litellm import ModelResponse
from PIL import Image

from src.canvas import Canvas
from src.critic import CriticFeedback
from src.workflow import CRITIC_FEEDBACK, PAINTER_SUMMARY, SUBJECT, create_workflow, run_workflow
from src.vision import CANVAS_LABEL, PREVIOUS_CANVAS_LABEL

SUBJECT_TEXT = "Draw a red square and a yellow sun."


def workflow_for(canvas: Canvas, rounds: int = 2) -> LoopAgent:
    return create_workflow(
        canvas,
        rounds,
        painter_model=LiteLlm(model="openai/mock-painter"),
        critic_model=LiteLlm(model="openai/mock-critic"),
    )


def reply(text: str) -> ModelResponse:
    return ModelResponse(choices=[{
        "message": {"role": "assistant", "content": text},
        "finish_reason": "stop",
    }])


def draw(name: str, arguments: dict, call_id: str) -> ModelResponse:
    return ModelResponse(choices=[{
        "message": {"role": "assistant", "tool_calls": [{
            "id": call_id,
            "type": "function",
            "function": {"name": name, "arguments": json.dumps(arguments)},
        }]},
        "finish_reason": "tool_calls",
    }])


def feedback(decision: str) -> CriticFeedback:
    improve = decision == "continue"
    return CriticFeedback(
        strengths=["The red square is visible."],
        issues=["There is no sun."] if improve else [],
        suggestions=["Draw a yellow ellipse in the upper-right area."] if improve else [],
        score=5 if improve else 9,
        decision=decision,
        reason="The scene needs a sun." if improve else "Both requested elements are visible.",
    )


@pytest.mark.parametrize("rounds", [0, -1, 31, 1.5, True, "2", None])
def test_rejects_invalid_iteration_limits(rounds: object) -> None:
    with pytest.raises(ValueError, match="integer from 1 to 30"):
        create_workflow(Canvas(), rounds)


def test_independent_workflows_bind_both_agents_to_the_correct_canvas() -> None:
    first, second = Canvas(), Canvas()
    separate = workflow_for(second, 30)
    loop = workflow_for(first)
    assert isinstance(loop, LoopAgent)
    assert [agent.name for agent in loop.sub_agents] == ["Painter", "Critic"]
    assert not loop.sub_agents[1].tools
    assert separate.max_iterations == 30
    fill = next(tool for tool in loop.sub_agents[0].tools if tool.__name__ == "fill_background")
    assert fill("#FF0000") == {"success": True}
    assert first.to_png_bytes() != second.to_png_bytes()
    for workflow, canvas in ((loop, first), (separate, second)):
        for agent in workflow.sub_agents:
            request = LlmRequest()
            agent.before_model_callback(Mock(spec=CallbackContext), request)
            assert request.contents[-1].parts[-1].inline_data.data == canvas.to_png_bytes()


def snapshot(messages: list[dict], *, expected_count: int = 1) -> bytes:
    images = [
        part["image_url"]["url"]
        for message in messages
        if isinstance(message["content"], list)
        for part in message["content"]
        if part["type"] == "image_url"
    ]
    assert len(images) == expected_count
    prefix, data = images[-1].split(",", 1)
    assert prefix == "data:image/png;base64"
    return base64.b64decode(data, validate=True)


def test_two_rounds_use_state_feedback_and_persist_canvas() -> None:
    canvas = Canvas()
    blank = canvas.to_png_bytes()
    first_critique = feedback("continue")
    second_critique = feedback("stop")
    transport = AsyncMock(side_effect=[
        draw("draw_rectangle", {"x1": 10, "y1": 10, "x2": 30, "y2": 30, "color": "#FF0000"}, "rect"),
        reply("I drew the red square."),
        reply(first_critique.model_dump_json()),
        draw("draw_ellipse", {"x1": 145, "y1": 10, "x2": 175, "y2": 40, "color": "#FFFF00"}, "sun"),
        reply("I added the sun and kept the square."),
        reply(second_critique.model_dump_json()),
    ])
    with patch("google.adk.models.lite_llm.LiteLLMClient.acompletion", transport):
        result = asyncio.run(run_workflow(workflow_for(canvas), SUBJECT_TEXT))

    calls = [call.kwargs for call in transport.await_args_list]
    assert [call["model"] for call in calls] == [
        "openai/mock-painter", "openai/mock-painter", "openai/mock-critic",
        "openai/mock-painter", "openai/mock-painter", "openai/mock-critic",
    ]
    messages = [call["messages"] for call in calls]
    assert all(SUBJECT_TEXT in request[0]["content"] for request in messages)
    assert "no previous Critic feedback" in messages[0][0]["content"]
    assert first_critique.model_dump_json() in messages[3][0]["content"]
    assert not calls[2]["tools"] and not calls[5]["tools"]
    assert snapshot(messages[0], expected_count=2) == blank
    first_png = snapshot(messages[1], expected_count=2)
    assert first_png != blank
    assert first_png == snapshot(messages[2]) == snapshot(messages[3], expected_count=2)
    final_png = snapshot(messages[4], expected_count=2)
    assert final_png != first_png
    assert final_png == snapshot(messages[5], expected_count=2) == canvas.to_png_bytes()
    first_critic_parts = messages[2][-1]["content"]
    assert [part["type"] for part in first_critic_parts] == ["text", "image_url"]
    assert first_critic_parts[0]["text"] == CANVAS_LABEL
    assert "Previous Critic feedback:" not in messages[2][0]["content"]

    comparison = messages[5][-1]["content"]
    assert [part["type"] for part in comparison] == ["text", "image_url", "text", "image_url"]
    assert comparison[0]["text"] == PREVIOUS_CANVAS_LABEL
    assert comparison[2]["text"] == CANVAS_LABEL
    assert comparison[1] == first_critic_parts[1]
    assert comparison[1] != comparison[3]
    assert "Previous Critic feedback:\n" + first_critique.model_dump_json() in messages[5][0]["content"]
    with Image.open(BytesIO(first_png)) as first, Image.open(BytesIO(final_png)) as final:
        assert first.getpixel((20, 20)) == final.getpixel((20, 20)) == (255, 0, 0)
        assert first.getpixel((160, 25)) == (255, 255, 255)
        assert final.getpixel((160, 25)) == (255, 255, 0)
    assert [event.author for event in result.events if {CRITIC_FEEDBACK, PAINTER_SUMMARY}
            & event.actions.state_delta.keys()] == ["Painter", "Critic", "Painter", "Critic"]
    stored = [event.actions.state_delta[CRITIC_FEEDBACK] for event in result.events
              if CRITIC_FEEDBACK in event.actions.state_delta]
    assert stored == [first_critique.model_dump(), second_critique.model_dump()]
    assert len({event.invocation_id for event in result.events}) == 1
    assert [(event.author, call.name) for event in result.events
            for call in event.get_function_calls()] == [
        ("Painter", "draw_rectangle"), ("Painter", "draw_ellipse"),
    ]
    assert result.state[SUBJECT] == SUBJECT_TEXT
    assert result.state[PAINTER_SUMMARY] == "I added the sun and kept the square."
    assert result.state[CRITIC_FEEDBACK] == second_critique.model_dump()
    assert [response.response for response in result.responses] == [{"success": True}] * 2


def test_rejects_malformed_feedback_before_next_painter_turn() -> None:
    transport = AsyncMock(side_effect=[reply("Painter summary."), reply('{"score": 999}')])
    with patch("google.adk.models.lite_llm.LiteLLMClient.acompletion", transport):
        result = asyncio.run(run_workflow(workflow_for(Canvas()), SUBJECT_TEXT))
    assert result.termination_reason == "error"
    assert "malformed structured Critic feedback" in result.error
    assert result.latest_feedback is None
    assert result.partial_round
    assert transport.await_count == 2


def test_model_call_limit_counts_across_agents_and_iterations() -> None:
    transport = AsyncMock(side_effect=[
        reply("Painter summary."), reply(feedback("continue").model_dump_json()),
        reply("Painter refinement."),
    ])
    with patch("google.adk.models.lite_llm.LiteLLMClient.acompletion", transport):
        result = asyncio.run(run_workflow(workflow_for(Canvas()), SUBJECT_TEXT, max_model_calls=3))
    assert transport.await_count == 3
    assert result.max_model_calls == 3
    assert result.termination_reason == "model_call_limit"
    assert result.completed_rounds == 1
    assert result.completed_painter_turns == 2
    assert result.completed_critic_turns == 1
    assert result.partial_round
    assert result.error and "budget of 3" in result.error
    assert result.latest_feedback == feedback("continue")


@pytest.mark.parametrize(("decision", "reason"), [
    ("stop", "critic_stop"),
    ("continue", "max_rounds"),
])
def test_default_workflow_finishes_tool_heavy_rounds(
    monkeypatch: pytest.MonkeyPatch, decision: str, reason: str,
) -> None:
    monkeypatch.setenv("ADK_MAX_LLM_CALLS", "1")
    canvas = Canvas()
    # Fifty-one serial tool exchanges exceed the former two-round budget of 50.
    tool_replies = [
        draw(
            "draw_rectangle",
            {"x1": x, "y1": 10, "x2": x, "y2": 30, "color": "#FF0000"},
            f"stripe-{x}",
        )
        for x in range(10, 61)
    ]
    transport = AsyncMock(side_effect=[
        *tool_replies,
        reply("I drew the red rectangle."),
        reply(feedback("continue").model_dump_json()),
        draw(
            "draw_ellipse",
            {"x1": 145, "y1": 10, "x2": 175, "y2": 40, "color": "#FFFF00"},
            "sun",
        ),
        reply("I added the sun."),
        reply(feedback(decision).model_dump_json()),
    ])
    with patch("google.adk.models.lite_llm.LiteLLMClient.acompletion", transport):
        result = asyncio.run(run_workflow(workflow_for(canvas, rounds=2), SUBJECT_TEXT))

    assert transport.await_count == 56
    assert len(result.calls) == len(result.responses) == 52
    assert all(response.response == {"success": True} for response in result.responses)
    assert result.succeeded and result.termination_reason == reason
    assert result.max_model_calls is None
    assert result.completed_rounds == 2 and not result.partial_round
    assert result.started_turns == ["Painter", "Critic"] * 2
    with Image.open(BytesIO(canvas.to_png_bytes())) as image:
        assert image.getpixel((60, 20)) == (255, 0, 0)
        assert image.getpixel((160, 25)) == (255, 255, 0)


@pytest.mark.parametrize(("rounds", "decisions", "scores", "reason"), [
    (30, ["stop"], [4], "critic_stop"),
    (30, ["continue", "continue", "stop"], [10, 9, 3], "critic_stop"),
    (3, ["continue"] * 3, [8, 8, 8], "max_rounds"),
    (30, ["continue"] * 30, [8] * 30, "max_rounds"),
    (1, ["stop"], [6], "critic_stop"),
])
def test_native_termination_follows_decision_and_round_cap(
    rounds: int, decisions: list[str], scores: list[int], reason: str
) -> None:
    critiques = [
        feedback(decision).model_copy(update={"score": score})
        for decision, score in zip(decisions, scores, strict=True)
    ]
    replies = [
        response for critique in critiques
        for response in (reply("Painter summary."), reply(critique.model_dump_json()))
    ]
    transport = AsyncMock(side_effect=replies)
    with patch("google.adk.models.lite_llm.LiteLLMClient.acompletion", transport):
        result = asyncio.run(run_workflow(workflow_for(Canvas(), rounds), SUBJECT_TEXT))

    assert result.succeeded and result.error is None
    assert result.termination_reason == reason
    assert result.max_rounds == rounds
    assert result.max_model_calls is None
    assert result.completed_rounds == len(decisions)
    assert result.completed_painter_turns == result.completed_critic_turns == len(decisions)
    assert result.started_turns == ["Painter", "Critic"] * len(decisions)
    assert not result.partial_round
    assert transport.await_count == 2 * len(decisions)
    assert result.latest_feedback == critiques[-1]
    assert result.state[CRITIC_FEEDBACK] == critiques[-1].model_dump()
    assert [event.author for event in result.events if event.actions.escalate] == (
        ["Critic"] if reason == "critic_stop" else []
    )
    for index, previous in enumerate(critiques[:-1], start=1):
        next_painter = transport.await_args_list[2 * index].kwargs["messages"][0]["content"]
        assert previous.model_dump_json() in next_painter
        next_critic = transport.await_args_list[2 * index + 1].kwargs["messages"]
        assert "Previous Critic feedback:\n" + previous.model_dump_json() in next_critic[0]["content"]
        snapshot(next_critic, expected_count=2)


@pytest.mark.parametrize(("bad_reply", "message"), [
    ('{"score": 999}', "malformed structured Critic feedback"),
    ("", "without fresh structured feedback"),
])
def test_missing_or_malformed_feedback_preserves_only_last_completed_round(
    bad_reply: str, message: str
) -> None:
    previous = feedback("continue")
    transport = AsyncMock(side_effect=[
        reply("Initial Painter summary."), reply(previous.model_dump_json()),
        reply("Refinement summary."), reply(bad_reply),
    ])
    with patch("google.adk.models.lite_llm.LiteLLMClient.acompletion", transport):
        result = asyncio.run(run_workflow(workflow_for(Canvas(), 5), SUBJECT_TEXT))
    assert result.termination_reason == "error"
    assert message in result.error
    assert result.completed_rounds == result.completed_critic_turns == 1
    assert result.completed_painter_turns == 2
    assert result.partial_round
    assert result.latest_feedback == previous
    assert result.state[CRITIC_FEEDBACK] == previous.model_dump()
    assert all(not event.actions.escalate for event in result.events)
    assert transport.await_count == 4


def test_independent_invocations_isolate_feedback_termination_and_canvas() -> None:
    first, second = Canvas(), Canvas()
    transport = AsyncMock(side_effect=[
        draw("fill_background", {"color": "#FF0000"}, "first-fill"),
        reply("Filled the background."), reply(feedback("stop").model_dump_json()),
        reply("Left the canvas white."), reply(feedback("continue").model_dump_json()),
    ])
    with patch("google.adk.models.lite_llm.LiteLLMClient.acompletion", transport):
        assert create_workflow(
            first, painter_model=LiteLlm(model="openai/mock-painter"),
            critic_model=LiteLlm(model="openai/mock-critic"),
        ).max_iterations == 30
        first_run = asyncio.run(run_workflow(workflow_for(first, 30), SUBJECT_TEXT))
        second_run = asyncio.run(run_workflow(workflow_for(second, 1), SUBJECT_TEXT))
    assert first_run.termination_reason == "critic_stop"
    assert second_run.termination_reason == "max_rounds"
    assert first_run.state[CRITIC_FEEDBACK]["decision"] == "stop"
    assert second_run.state[CRITIC_FEEDBACK]["decision"] == "continue"
    assert "no previous Critic feedback" in transport.await_args_list[3].kwargs["messages"][0]["content"]
    assert snapshot(transport.await_args_list[3].kwargs["messages"], expected_count=2) == second.to_png_bytes()
    assert second.to_png_bytes() == Canvas().to_png_bytes() != first.to_png_bytes()
