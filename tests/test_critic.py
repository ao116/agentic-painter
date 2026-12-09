import asyncio
import base64
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from google.adk.agents import LlmAgent
from google.adk.models.lite_llm import LiteLlm
from google.genai import types
from litellm import ModelResponse
from PIL import Image
from pydantic import ValidationError

from scripts import demo_critic
from src.canvas import Canvas
from src.config import Config
from src.critic import CriticFeedback, create_critic
from src.execution import AgentResult, run_agent


def feedback_data() -> dict:
    return {
        "strengths": [],
        "issues": ["The sky is missing."],
        "suggestions": ["Draw a blue rectangle across the upper half."],
        "score": 4,
        "decision": "continue",
        "reason": "The scene needs a blue sky to match the subject.",
    }


@pytest.mark.parametrize(("field", "value"), [
    ("score", -1), ("score", 11), ("score", True), ("score", 4.5),
    ("decision", "retry"), ("suggestions", []), ("suggestions", [" "]),
    ("reason", " "),
])
def test_feedback_rejects_invalid_values(field: str, value: object) -> None:
    data = feedback_data()
    data[field] = value
    with pytest.raises(ValidationError):
        CriticFeedback.model_validate(data)


def test_stop_feedback_round_trips_with_empty_issues_and_suggestions() -> None:
    data = feedback_data() | {
        "decision": "stop", "issues": [], "suggestions": [], "reason": "The subject is complete."
    }
    feedback = CriticFeedback.model_validate(data)
    assert CriticFeedback.model_validate_json(feedback.model_dump_json()) == feedback


def test_critic_sends_independent_images_and_native_feedback_schema() -> None:
    first, second = Canvas(), Canvas()
    second.fill_background("#00FF00")
    second.draw_rectangle(10, 10, 20, 20, "#101010")
    originals = [first.to_png_bytes(), second.to_png_bytes()]
    model = LiteLlm(model="openai/offline-critic")
    with patch("src.critic.create_model", side_effect=AssertionError("Unexpected model load")):
        critics = [create_critic(canvas, model=model) for canvas in (first, second)]
    for agent in critics:
        assert isinstance(agent, LlmAgent)
        assert agent.name == "Critic"
        assert agent.model is model
        assert not agent.tools
        assert agent.before_model_callback is not None
        assert agent.output_schema is CriticFeedback

    feedback = CriticFeedback.model_validate(feedback_data())
    completion = ModelResponse(choices=[{
        "message": {"role": "assistant", "content": feedback.model_dump_json()},
        "finish_reason": "stop",
    }])
    transport = AsyncMock(return_value=completion)
    prompt = types.Content(role="user", parts=[types.Part.from_text(text="Evaluate a house.")])
    with patch("google.adk.models.lite_llm.LiteLLMClient.acompletion", transport):
        results = [asyncio.run(run_agent(agent, prompt)) for agent in critics]

    assert transport.await_count == 2
    for request, image, result in zip(transport.await_args_list, originals, results, strict=True):
        assert CriticFeedback.model_validate_json(result.text) == feedback
        assert not result.calls and not result.responses
        params = request.kwargs
        assert not params["tools"]
        assert params["messages"][-2]["content"] == "Evaluate a house."
        uri = params["messages"][-1]["content"][-1]["image_url"]["url"]
        prefix, encoded = uri.split(",", 1)
        assert prefix == "data:image/png;base64"
        assert base64.b64decode(encoded, validate=True) == image
        schema = params["response_format"]["json_schema"]["schema"]
        assert schema["properties"]["decision"]["enum"] == ["continue", "stop"]
    assert [first.to_png_bytes(), second.to_png_bytes()] == originals


def test_malformed_demo_response_is_reported_without_creating_feedback(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(demo_critic, "OUTPUT", tmp_path)
    config = Config("offline-key", "https://example.test/v1", "offline-model")
    canvas = Canvas()
    before = canvas.to_png_bytes()
    with patch("scripts.demo_critic.run_agent", new=AsyncMock(
        return_value=AgentResult(text="malformed model output")
    )):
        assert not asyncio.run(demo_critic.evaluate(config, "invalid", canvas))

    assert "invalid Critic feedback" in capsys.readouterr().out
    assert not (tmp_path / "invalid.json").exists()
    assert canvas.to_png_bytes() == before


def test_loading_png_preserves_pixels_and_creates_independent_images(tmp_path: Path) -> None:
    source = Canvas()
    source.draw_rectangle(0, 0, 90, 90, "#123456")
    path = tmp_path / "source.png"
    source.save_png(path)
    first, second = Canvas.from_png(path), Canvas.from_png(path)
    before = source.to_png_bytes()
    assert first.to_png_bytes() == second.to_png_bytes() == before
    first.fill_background("#000000")
    assert second.to_png_bytes() == source.to_png_bytes() == path.read_bytes() == before


@pytest.mark.parametrize(("format_name", "mode", "size"), [
    ("PNG", "RGB", (199, 200)),
    ("PNG", "RGBA", (200, 200)),
    ("JPEG", "RGB", (200, 200)),
])
def test_loading_png_rejects_wrong_format_mode_or_dimensions(
    tmp_path: Path, format_name: str, mode: str, size: tuple[int, int]
) -> None:
    path = tmp_path / "invalid.png"
    with Image.new(mode, size) as image:
        image.save(path, format=format_name)
    with pytest.raises(ValueError, match="Expected a 200 × 200 RGB PNG"):
        Canvas.from_png(path)
