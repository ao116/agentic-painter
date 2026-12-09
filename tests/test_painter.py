import asyncio
import base64
import json
from io import BytesIO
from unittest.mock import AsyncMock, patch

import pytest
from google.adk.agents import LlmAgent
from google.adk.agents.run_config import RunConfig
from google.adk.models.lite_llm import LiteLlm
from google.adk.tools import FunctionTool
from google.genai import types
from litellm import ModelResponse
from PIL import Image

from src.canvas import Canvas
from src.drawing_tools import create_drawing_tools
from src.execution import AgentModelCallLimitExceeded, run_agent
from src.painter import create_painter


def test_drawing_tool_schemas() -> None:
    tools = create_drawing_tools(Canvas())
    coordinates = {"x1", "y1", "x2", "y2", "color", "opacity"}
    expected = {
        "draw_line": coordinates | {"width"},
        "draw_rectangle": coordinates,
        "draw_ellipse": coordinates,
        "draw_polygon": {"points", "color", "opacity"},
        "fill_background": {"color"},
        "draw_gradient": (coordinates - {"color"}) | {"start_color", "end_color", "direction"},
        "draw_bezier_curve": {"points", "color", "width", "opacity"},
        "draw_glow": {"x", "y", "radius", "color", "opacity"},
        "draw_points": {"points", "radius", "color", "opacity"},
    }
    declarations = [FunctionTool(tool)._get_declaration() for tool in tools]
    assert [declaration.name for declaration in declarations] == list(expected)
    for declaration in declarations:
        schema = declaration.parameters_json_schema
        assert set(schema["properties"]) == expected[declaration.name]
    line = declarations[0].parameters_json_schema
    assert line["properties"]["width"]["default"] == 1
    assert "width" not in line["required"]
    polygon = declarations[3].parameters_json_schema
    assert polygon["properties"]["points"]["items"] == {
        "type": "array", "items": {"type": "integer"}
    }


def test_drawing_wrappers_target_their_canvas_and_report_errors() -> None:
    canvas = Canvas()
    other = Canvas()
    tools = {tool.__name__: tool for tool in create_drawing_tools(canvas)}
    other_tools = {tool.__name__: tool for tool in create_drawing_tools(other)}
    assert other_tools["fill_background"]("#FFFF00") == {"success": True}
    operations = [
        ("fill_background", ("#EEEEEE",), (0, 0), (238, 238, 238)),
        ("draw_line", (10, 10, 20, 10, "#000000"), (15, 10), (0, 0, 0)),
        ("draw_rectangle", (30, 30, 40, 40, "#FF0000"), (35, 35), (255, 0, 0)),
        ("draw_ellipse", (50, 50, 70, 70, "#0000FF"), (60, 60), (0, 0, 255)),
        ("draw_polygon", ([[80, 80], [90, 80], [85, 90]], "#00FF00"), (85, 85), (0, 255, 0)),
    ]
    for name, args, point, color in operations:
        assert json.loads(json.dumps(tools[name](*args))) == {"success": True}
        with Image.open(BytesIO(canvas.to_png_bytes())) as image:
            assert image.getpixel(point) == color
    with Image.open(BytesIO(other.to_png_bytes())) as image:
        assert image.getextrema() == ((255, 255), (255, 255), (0, 0))

    snapshot = canvas.to_png_bytes()
    error = tools["draw_polygon"]([[0, 0], [1, 1], [200, 1]], "#FF0000")
    assert json.loads(json.dumps(error)) == error
    assert error["success"] is False
    assert "vertex 2 x" in error["error"]
    assert canvas.to_png_bytes() == snapshot


def test_wrapper_does_not_hide_unexpected_errors() -> None:
    canvas = Canvas()
    tool = next(tool for tool in create_drawing_tools(canvas) if tool.__name__ == "fill_background")
    with patch.object(canvas, "fill_background", side_effect=RuntimeError("unexpected")):
        with pytest.raises(RuntimeError, match="unexpected"):
            tool("#000000")


def polygon_call() -> ModelResponse:
    return ModelResponse(choices=[{
        "message": {
            "role": "assistant",
            "tool_calls": [{
                "id": "draw_1",
                "type": "function",
                "function": {
                    "name": "draw_polygon",
                    "arguments": '{"points":[[10,10],[30,10],[20,30]],"color":"#FF0000"}',
                },
            }],
        },
        "finish_reason": "tool_calls",
    }])


def test_painter_executes_an_adk_tool_and_returns_result_to_model() -> None:
    canvas = Canvas()
    model = LiteLlm(model="openai/offline-model")
    with patch("src.painter.create_model", side_effect=AssertionError("Unexpected model load")):
        agent = create_painter(canvas, model=model)
    assert isinstance(agent, LlmAgent)
    assert agent.name == "Painter"
    assert agent.model is model
    assert len(agent.tools) == 9
    transport = AsyncMock(side_effect=[
        polygon_call(),
        ModelResponse(choices=[{
            "message": {"role": "assistant", "content": "I drew a red triangle."},
            "finish_reason": "stop",
        }]),
    ])

    with patch("google.adk.models.lite_llm.LiteLLMClient.acompletion", transport):
        result = asyncio.run(run_agent(
            agent, types.Content(role="user", parts=[types.Part.from_text(text="Draw a triangle.")])
        ))

    assert result.text == "I drew a red triangle."
    assert result.calls[0].name == "draw_polygon"
    assert result.responses[0].id == result.calls[0].id == "draw_1"
    assert result.responses[0].response == {"success": True}
    messages = transport.await_args.kwargs["messages"]
    tool_message = next(message for message in messages if message["role"] == "tool")
    assert tool_message["tool_call_id"] == "draw_1"
    assert json.loads(tool_message["content"]) == {"success": True}
    with Image.open(BytesIO(canvas.to_png_bytes())) as image:
        assert image.getpixel((20, 15)) == (255, 0, 0)
        assert image.getpixel((0, 0)) == (255, 255, 255)


def test_painter_model_call_limit_is_reported() -> None:
    agent = create_painter(Canvas(), model=LiteLlm(model="openai/offline-model"))
    transport = AsyncMock(return_value=polygon_call())
    with patch("google.adk.models.lite_llm.LiteLLMClient.acompletion", transport):
        with pytest.raises(AgentModelCallLimitExceeded) as error:
            asyncio.run(run_agent(
                agent,
                types.Content(role="user", parts=[types.Part.from_text(text="Draw a triangle.")]),
                run_config=RunConfig(max_llm_calls=1),
            ))
    assert transport.await_count == 1
    assert len(error.value.result.calls) == 1
    assert error.value.result.responses[0].response == {"success": True}


def test_advanced_tools_update_the_png_sent_to_the_next_model_turn() -> None:
    canvas = Canvas()
    painter = create_painter(canvas, model=LiteLlm(model="openai/offline-model"))
    operations = {
        "draw_gradient": {
            "x1": 10, "y1": 10, "x2": 14, "y2": 14,
            "start_color": "#000000", "end_color": "#FF0000", "direction": "horizontal",
        },
        "draw_bezier_curve": {
            "points": [[20, 20], [24, 45], [34, 45], [40, 20]], "color": "#0000FF",
            "width": 2, "opacity": 0.5,
        },
        "draw_glow": {"x": 60, "y": 60, "radius": 8, "color": "#FF0000"},
        "draw_points": {"points": [[90, 90], [100, 100]], "color": "#000000"},
    }
    transport = AsyncMock(side_effect=[
        ModelResponse(choices=[{
            "message": {"role": "assistant", "tool_calls": [
                {"id": name, "type": "function",
                 "function": {"name": name, "arguments": json.dumps(args)}}
                for name, args in operations.items()
            ]},
            "finish_reason": "tool_calls",
        }]),
        ModelResponse(choices=[{
            "message": {"role": "assistant", "content": "The sampler is drawn."},
            "finish_reason": "stop",
        }]),
    ])
    with patch("google.adk.models.lite_llm.LiteLLMClient.acompletion", transport):
        result = asyncio.run(run_agent(
            painter, types.Content(role="user", parts=[types.Part.from_text(text="Draw a sampler.")])
        ))

    assert [call.name for call in result.calls] == list(operations)
    assert [response.response for response in result.responses] == [{"success": True}] * 4
    first, second = [call.kwargs for call in transport.await_args_list]
    schemas = {tool["function"]["name"]: tool["function"]["parameters"] for tool in first["tools"]}
    assert schemas["draw_gradient"]["properties"]["direction"]["enum"] == ["horizontal", "vertical"]
    assert schemas["draw_glow"]["properties"]["opacity"]["type"] == "number"
    assert schemas["draw_bezier_curve"]["properties"]["points"]["items"]["items"]["type"] == "integer"

    assert [message["tool_call_id"] for message in second["messages"] if message["role"] == "tool"] == list(operations)
    uri = second["messages"][-1]["content"][-1]["image_url"]["url"]
    png = base64.b64decode(uri.removeprefix("data:image/png;base64,"), validate=True)
    assert png == canvas.to_png_bytes()
    with Image.open(BytesIO(png)) as image:
        assert image.getpixel((14, 14)) == (255, 0, 0)
        assert image.getpixel((20, 20)) == (127, 127, 255)
        assert image.getpixel((60, 60)) == (255, 0, 0)
        assert image.getpixel((90, 90)) == (0, 0, 0)
