import asyncio
import base64
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from litellm import ModelResponse
from PIL import Image

from scripts import smoke_test_model
from src.config import Config
from src.model import create_model


@pytest.fixture
def config() -> Config:
    return Config("offline-key", "https://example.test/v1", "offline-model")


def test_factory_uses_runtime_config(config: Config) -> None:
    with patch("src.model.load_config", return_value=config) as load:
        with patch("src.model.LiteLlm") as constructor:
            assert create_model() is constructor.return_value
    load.assert_called_once_with()
    constructor.assert_called_once()
    options = constructor.call_args.kwargs
    assert options["model"] == "openai/offline-model"
    assert options["api_base"] == config.api_base
    assert options["api_key"] == config.api_key


def completion(message: dict, finish_reason: str = "stop") -> ModelResponse:
    return ModelResponse(choices=[{"message": message, "finish_reason": finish_reason}])


def test_tool_executes_and_result_reaches_next_model_turn(config: Config) -> None:
    transport = AsyncMock(side_effect=[
        completion(
            {
                "role": "assistant",
                "tool_calls": [{
                    "id": "call_1",
                    "type": "function",
                    "function": {"name": "multiply", "arguments": '{"a":17,"b":23}'},
                }],
            },
            "tool_calls",
        ),
        completion({"role": "assistant", "content": "391"}),
    ])

    with patch("google.adk.models.lite_llm.LiteLLMClient.acompletion", transport):
        assert asyncio.run(smoke_test_model.run_check("tool", config))

    assert transport.await_count == 2
    messages = transport.await_args.kwargs["messages"]
    tool_message = next(message for message in messages if message["role"] == "tool")
    assert tool_message["tool_call_id"] == "call_1"
    assert "391" in tool_message["content"]


def test_vision_passes_saved_png_to_litellm(
    config: Config, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = tmp_path / "smoke_tests" / "sample.png"
    monkeypatch.setattr(smoke_test_model, "OUTPUT_IMAGE", path)
    transport = AsyncMock(return_value=completion({
        "role": "assistant",
        "content": "A red circle in the upper left and a blue square in the lower right.",
    }))

    with patch("google.adk.models.lite_llm.LiteLLMClient.acompletion", transport):
        assert asyncio.run(smoke_test_model.run_check("vision", config))

    message = transport.await_args.kwargs["messages"][-1]
    image_part, text_part = message["content"]
    prefix, data = image_part["image_url"]["url"].split(",", 1)
    assert prefix == "data:image/png;base64"
    assert base64.b64decode(data, validate=True) == path.read_bytes()
    assert text_part["text"] == smoke_test_model.VISION_PROMPT
    with Image.open(path) as image:
        assert (image.format, image.mode, image.size) == ("PNG", "RGB", (200, 200))
        assert image.getpixel((0, 0)) == (255, 255, 255)
        assert image.getpixel((50, 50)) == (255, 0, 0)
        assert image.getpixel((150, 150)) == (0, 0, 255)


def test_provider_failure_does_not_print_provider_details(
    config: Config, capsys: pytest.CaptureFixture[str]
) -> None:
    class ProviderError(Exception):
        status_code = 401

    transport = AsyncMock(side_effect=ProviderError(f"Authorization: Bearer {config.api_key}"))
    with patch("google.adk.models.lite_llm.LiteLLMClient.acompletion", transport):
        assert not asyncio.run(smoke_test_model.run_check("text", config))

    output = capsys.readouterr().out
    assert "HTTP 401" in output
    assert config.api_key not in output
    assert "Authorization:" not in output
