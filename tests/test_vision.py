import asyncio
import base64
import json
from io import BytesIO
from unittest.mock import AsyncMock, Mock, patch

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.lite_llm import LiteLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.sessions import InMemorySessionService
from google.genai import types
from litellm import ModelResponse
from PIL import Image

from src.canvas import Canvas
from src.execution import run_agent
from src.painter import create_painter
from src.vision import CANVAS_LABEL, GRID_LABEL, create_canvas_vision_callback, render_coordinate_grid


def test_callback_replaces_its_snapshot_without_mutating_history() -> None:
    canvas = Canvas()
    unrelated = Canvas()
    unrelated.fill_background("#0000FF")
    user = types.Content(role="user", parts=[
        types.Part.from_text(text=CANVAS_LABEL),
        types.Part.from_bytes(data=unrelated.to_png_bytes(), mime_type="image/png"),
    ])
    call = types.Content(role="model", parts=[
        types.Part.from_function_call(name="draw_line", args={}),
    ])
    response = types.Content(role="user", parts=[
        types.Part.from_function_response(name="draw_line", response={"success": True}),
    ])
    history = [user, call, response]
    original = [message.model_dump() for message in history]
    request = LlmRequest(contents=history)
    # Exercise the case where the request shares the original history list.
    request.contents = history
    request.config.system_instruction = "Keep this instruction."
    callback = create_canvas_vision_callback(canvas)
    context = Mock(spec=CallbackContext)

    assert callback(context, request) is None
    initial = request.contents[-1].parts[1].inline_data.data
    assert initial == canvas.to_png_bytes()
    canvas.fill_background("#FF0000")
    callback(context, request)

    assert request.contents[:-1] == history
    assert [message.model_dump() for message in history] == original
    assert request.config.system_instruction == "Keep this instruction."
    assert len(request.contents) == 4
    snapshot = request.contents[-1]
    assert snapshot.role == "user"
    assert snapshot.parts[0].text == CANVAS_LABEL
    part = snapshot.parts[1].inline_data
    assert part.mime_type == "image/png"
    assert part.data == canvas.to_png_bytes() != initial
    with Image.open(BytesIO(part.data)) as rendered:
        assert (rendered.format, rendered.mode, rendered.size) == ("PNG", "RGB", (200, 200))
        assert rendered.getpixel((0, 0)) == (255, 0, 0)

    separate_request = LlmRequest()
    create_canvas_vision_callback(unrelated)(context, separate_request)
    assert separate_request.contents[0].parts[1].inline_data.data == unrelated.to_png_bytes()
    assert separate_request.contents[0].parts[1].inline_data.data != part.data


def test_painter_sends_fresh_png_after_tool_exchange_without_storing_it() -> None:
    canvas = Canvas()
    initial = canvas.to_png_bytes()
    painter = create_painter(canvas, model=LiteLlm(model="openai/offline-model"))
    sessions = InMemorySessionService()
    transport = AsyncMock(side_effect=[
        ModelResponse(choices=[{
            "message": {"role": "assistant", "tool_calls": [{
                "id": "draw_1",
                "type": "function",
                "function": {
                    "name": "draw_rectangle",
                    "arguments": '{"x1":10,"y1":10,"x2":30,"y2":30,"color":"#00FF00"}',
                },
            }]},
            "finish_reason": "tool_calls",
        }]),
        ModelResponse(choices=[{
            "message": {"role": "assistant", "content": "I drew a green square."},
            "finish_reason": "stop",
        }]),
    ])

    async def invoke():
        result = await run_agent(
            painter,
            types.Content(role="user", parts=[types.Part.from_text(text="Draw a square.")]),
        )
        stored = await sessions.list_sessions(app_name="agentic_painter", user_id="smoke_test")
        session = await sessions.get_session(
            app_name="agentic_painter", user_id="smoke_test", session_id=stored.sessions[0].id
        )
        return result, session

    with (
        patch("src.execution.InMemorySessionService", return_value=sessions),
        patch("google.adk.models.lite_llm.LiteLLMClient.acompletion", transport),
    ):
        result, session = asyncio.run(invoke())

    assert result.text == "I drew a green square."
    assert transport.await_count == 2
    first, second = [call.kwargs["messages"] for call in transport.await_args_list]
    assert [message["role"] for message in first] == ["system", "user", "user"]
    assert [message["role"] for message in second] == [
        "system", "user", "assistant", "tool", "user",
    ]
    assert first[:2] == second[:2]
    assert second[2]["tool_calls"][0]["id"] == second[3]["tool_call_id"] == "draw_1"
    assert json.loads(second[3]["content"]) == {"success": True}
    for messages, png, expected_pixel in (
        (first, initial, (255, 255, 255)),
        (second, canvas.to_png_bytes(), (0, 255, 0)),
    ):
        assert sum(isinstance(message["content"], list) for message in messages) == 1
        grid_label, grid_attachment, label, attachment = messages[-1]["content"]
        assert grid_label["text"] == GRID_LABEL
        grid_prefix, grid_encoded = grid_attachment["image_url"]["url"].split(",", 1)
        assert grid_prefix == "data:image/png;base64"
        assert base64.b64decode(grid_encoded, validate=True) == render_coordinate_grid(png)
        assert label["text"] == CANVAS_LABEL
        prefix, encoded = attachment["image_url"]["url"].split(",", 1)
        assert prefix == "data:image/png;base64"
        assert base64.b64decode(encoded, validate=True) == png
        with Image.open(BytesIO(png)) as image:
            assert image.getpixel((20, 20)) == expected_pixel

    parts = [part for event in session.events if event.content for part in event.content.parts]
    assert any(part.function_response for part in parts)
    assert all(not part.inline_data and part.text not in (CANVAS_LABEL, GRID_LABEL) for part in parts)



def test_coordinate_grid_draws_guides_and_labels_on_a_separate_image() -> None:
    canvas = Canvas()
    canvas.fill_background("#AA3366")
    before = canvas.to_png_bytes()
    with Image.open(BytesIO(render_coordinate_grid(before))) as reference:
        assert (reference.format, reference.mode, reference.size) == ("PNG", "RGB", (260, 260))
        assert reference.getpixel((40, 40)) == (170, 51, 102)
        for coordinate in range(25, 199, 25):
            assert reference.getpixel((30 + coordinate, 40)) != (170, 51, 102)
            assert reference.getpixel((40, 30 + coordinate)) != (170, 51, 102)
        for coordinate in (0, 199):
            assert reference.getpixel((30 + coordinate, 40)) == (0, 136, 168)
            assert reference.getpixel((40, 30 + coordinate)) == (0, 136, 168)
        for coordinate in (*range(0, 199, 25), 199):
            x_label = reference.crop((20 + coordinate, 13, 41 + coordinate, 27))
            y_label = reference.crop((5, 24 + coordinate, 26, 37 + coordinate))
            assert x_label.getextrema()[0][0] < 100
            assert y_label.getextrema()[0][0] < 100
    assert canvas.to_png_bytes() == before
