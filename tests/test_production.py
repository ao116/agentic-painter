import asyncio
import base64
import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from google.adk.events import Event
from google.genai import types
from litellm import ModelResponse
from PIL import Image

import main
from src.config import Config
from src.conversation_logger import ConversationLogger, render_markdown
from src.run_artifacts import RunArtifacts

CONFIG = Config("test-secret-value", "https://private.example/v1", "offline-model")


def reply(text: str) -> ModelResponse:
    return ModelResponse(choices=[{
        "message": {"role": "assistant", "content": text}, "finish_reason": "stop"
    }])


def draw(identifier: str, x1: int, color: str, text: str | None = None) -> ModelResponse:
    return ModelResponse(choices=[{
        "message": {"role": "assistant", "content": text, "tool_calls": [{
            "id": identifier, "type": "function",
            "function": {
                "name": "draw_rectangle",
                "arguments": json.dumps({"x1": x1, "y1": 10, "x2": x1 + 10, "y2": 20, "color": color}),
            },
        }]},
        "finish_reason": "tool_calls",
    }])


def critique(decision: str) -> ModelResponse:
    return reply(json.dumps({
        "strengths": ["A visible object."], "issues": [],
        "suggestions": ["Draw another object."] if decision == "continue" else [],
        "score": 6, "decision": decision, "reason": "The scene was evaluated.",
    }))


def invoke(tmp_path: Path, arguments: list[str], responses: list, inputs=None):
    transport = AsyncMock(side_effect=responses)
    with (
        patch("main.load_config", return_value=CONFIG),
        patch("sys.argv", ["main.py", "--output-dir", str(tmp_path), "--no-terminal-image", *arguments]),
        patch("builtins.input", side_effect=inputs),
        patch("google.adk.models.lite_llm.LiteLLMClient.acompletion", transport),
    ):
        status = main.main()
    return status, transport


def read_run(directory: Path) -> tuple[dict, list[dict]]:
    summary = json.loads((directory / "run_summary.json").read_text())
    records = [json.loads(line) for line in (directory / "conversation.jsonl").read_text().splitlines()]
    return summary, records


def sent_png(request) -> bytes:
    messages = request.kwargs["messages"]
    uri = messages[-1]["content"][-1]["image_url"]["url"]
    return base64.b64decode(uri.split(",", 1)[1], validate=True)


def test_production_saves_each_exact_evaluated_image_and_logs_actual_events(tmp_path: Path) -> None:
    status, transport = invoke(tmp_path, ["--subject", "Draw two colored squares"], [
        draw("bad", 200, "#FF0000"), draw("red", 10, "#FF0000"), reply("I drew the red square."),
        critique("continue"), draw("blue", 30, "#0000FF", "I will add blue."), reply("I added blue."), critique("stop"),
    ])
    assert status == 0
    directory, = tmp_path.iterdir()
    summary, records = read_run(directory)
    assert summary["termination_reason"] == "critic_stop"
    assert summary["max_rounds"] == 30
    assert summary["max_model_calls"] is None
    assert summary["completed_rounds"] == 2
    assert summary["round_images"] == ["round_001.png", "round_002.png"]
    assert summary["tool_calls"] == {
        "total": 3, "by_type": {"draw_rectangle": 3}, "successful": 2, "failed": 1, "unconfirmed": 0
    }
    assert not (directory / "partial.png").exists()
    first, second = [directory / name for name in summary["round_images"]]
    assert first.read_bytes() == sent_png(transport.await_args_list[3])
    assert second.read_bytes() == sent_png(transport.await_args_list[6])
    assert (directory / "final.png").read_bytes() == second.read_bytes() != first.read_bytes()
    with Image.open(first) as earlier, Image.open(second) as final:
        assert (final.mode, final.size) == ("RGB", (200, 200))
        assert earlier.getpixel((34, 15)) == (255, 255, 255)
        assert final.getpixel((34, 15)) == (0, 0, 255)
    events = [entry for entry in records if entry["kind"] == "adk_event"]
    assert len({event["event_id"] for event in events}) == len(events)
    assert [event["author"] for event in events if event["turn_started"]] == ["Painter", "Critic"] * 2
    assert [event["author"] for event in events if event["turn_completed"]] == ["Painter", "Critic"] * 2
    mid_turn = next(event for event in events if "I will add blue." in event["messages"])
    assert mid_turn["tool_calls"] and not mid_turn["turn_completed"]
    assert records[1]["kind"] == "user_request"
    assert records[1]["messages"] == ["Draw two colored squares"]
    calls = [call for event in events for call in event["tool_calls"]]
    assert calls[0]["arguments"]["x1"] == 200
    responses = [response for event in events for response in event["tool_responses"]]
    assert responses[0]["outcome"] == "failed"
    assert "199" in responses[0]["response"]["error"]
    evaluated = [event for event in events if event["critic_feedback"]]
    assert [event["image"] for event in evaluated] == summary["round_images"]
    assert evaluated[-1]["critic_feedback"]["decision"] == "stop" and evaluated[-1]["escalated"]
    regenerated = tmp_path / "regenerated.md"
    render_markdown(directory / "conversation.jsonl", regenerated)
    assert regenerated.read_bytes() == (directory / "conversation.md").read_bytes()


def test_interactive_requests_use_fresh_canvas_and_artifacts(tmp_path: Path) -> None:
    status, transport = invoke(tmp_path, [], [
        draw("one", 10, "#FF0000"), reply("Red."), critique("stop"),
        draw("two", 30, "#0000FF"), reply("Blue."), critique("stop"),
    ], inputs=["Draw a square", "Draw a square", "", "quit"])
    assert status == 0
    runs = list(tmp_path.iterdir())
    assert len(runs) == 2
    assert sent_png(transport.await_args_list[0]) == sent_png(transport.await_args_list[3])
    final_images = [(directory / "final.png").read_bytes() for directory in runs]
    assert final_images[0] != final_images[1]
    assert all(read_run(directory)[0]["completed_rounds"] == 1 for directory in runs)


@pytest.mark.parametrize(("extra", "following", "reason"), [
    (["--max-model-calls", "5"], [], "model_call_limit"),
    ([], [reply('{"score": 999}')], "error"),
])
def test_partial_round_is_separate_and_completed_image_is_preserved(
    tmp_path: Path, extra: list[str], following: list, reason: str
) -> None:
    status, _ = invoke(tmp_path, ["--subject", "Draw shapes", *extra], [
        draw("first", 10, "#FF0000"), reply("Red."), critique("continue"),
        draw("second", 30, "#0000FF"), reply("Blue."), *following,
    ])
    assert status == 1
    directory, = tmp_path.iterdir()
    summary, records = read_run(directory)
    assert summary["termination_reason"] == reason
    assert summary["max_model_calls"] == (5 if reason == "model_call_limit" else None)
    assert summary["partial_round"] and summary["completed_rounds"] == 1
    assert summary["round_images"] == ["round_001.png"]
    assert summary["partial_image"] == "partial.png"
    assert (directory / "final.png").read_bytes() == (directory / "round_001.png").read_bytes()
    assert (directory / "partial.png").read_bytes() != (directory / "final.png").read_bytes()
    assert records[-1]["termination_reason"] == reason


def test_safe_filenames_and_log_redaction(tmp_path: Path) -> None:
    first = RunArtifacts(tmp_path, "../../Secret garden / fine")
    second = RunArtifacts(tmp_path, "../../Secret garden / fine")
    assert first.directory.parent == second.directory.parent == tmp_path
    assert first.directory != second.directory
    assert "secret-garden-fine" in first.directory.name
    log = ConversationLogger(first.directory, secrets=(CONFIG.api_key, CONFIG.api_base))
    event = Event(author="Painter", content=types.Content(role="model", parts=[
        types.Part.from_text(text=f"Garden {CONFIG.api_key}\nAuthorization: Bearer other-token"),
        types.Part.from_bytes(data=b"raw-image-bytes", mime_type="image/png"),
        types.Part.from_function_call(name="draw_line", args={
            "x1": 12, "api_key": "invented-key", "color": "#000000",
        }),
    ]))
    log.record_event(event)
    log.record_event(event)
    log.finish_calls()
    log.write_markdown()
    text = log.path.read_text()
    assert text.count(event.id) == 1
    assert all(token not in text for token in (
        CONFIG.api_key, "other-token", "invented-key", "raw-image-bytes", "data:image",
    ))
    assert log.outcomes["unconfirmed"] == 1
    assert '"x1": 12' in text and "Garden" in text


@pytest.mark.parametrize("arguments", [
    ["--max-rounds", "31"], ["--max-model-calls", "0"], ["--terminal-width", "-1"],
    ["--subject", " "],
])
def test_cli_validates_before_loading_credentials(arguments: list[str]) -> None:
    with patch("sys.argv", ["main.py", *arguments]), patch("main.load_config") as load:
        with pytest.raises(SystemExit) as error:
            main.main()
        assert error.value.code == 2
        load.assert_not_called()


def test_help_needs_no_credentials() -> None:
    with patch("sys.argv", ["main.py", "--help"]), patch("main.load_config") as load:
        with pytest.raises(SystemExit) as error:
            main.main()
        assert error.value.code == 0
        load.assert_not_called()


def test_interrupted_critique_saves_partial_canvas_and_failure_metadata(tmp_path: Path) -> None:
    status, _ = invoke(tmp_path, ["--subject", "Draw a red square"], [
        draw("red", 10, "#FF0000"), reply("Red square drawn."), asyncio.CancelledError(),
    ])
    assert status == 130
    directory, = tmp_path.iterdir()
    summary, records = read_run(directory)
    assert summary["interrupted"] and summary["partial_round"]
    assert summary["termination_reason"] == "error"
    assert summary["completed_rounds"] == 0
    assert summary["final_image"] is None
    assert summary["round_images"] == []
    assert (directory / "partial.png").exists()
    assert records[-1]["error"] == "Drawing interrupted."


def test_output_failure_is_reported_in_summary(tmp_path: Path) -> None:
    with patch.object(RunArtifacts, "save_round", side_effect=OSError("write failed")):
        status, _ = invoke(tmp_path, ["--subject", "Draw a square"], [
            draw("red", 10, "#FF0000"), reply("Red square drawn."), critique("stop"),
        ])
    assert status == 1
    directory, = tmp_path.iterdir()
    summary, records = read_run(directory)
    assert summary["termination_reason"] == "error"
    assert "write or display a run artifact" in summary["error"]
    assert summary["round_images"] == []
    assert any(event.get("critic_feedback") for event in records)


def test_existing_workflow_demo_can_save_diagnostic_rounds(tmp_path: Path) -> None:
    from scripts.demo_workflow import demonstrate

    transport = AsyncMock(side_effect=[
        draw("red", 10, "#FF0000"), reply("Red square drawn."), critique("stop"),
    ])
    with patch("google.adk.models.lite_llm.LiteLLMClient.acompletion", transport):
        status = asyncio.run(demonstrate(
            CONFIG, "Draw a square", 2, None, tmp_path / "final.png", round_snapshots=True
        ))
    assert status == 0
    assert (tmp_path / "diagnostics" / "painter-turn-01.png").read_bytes() == (
        tmp_path / "final.png"
    ).read_bytes()


@pytest.mark.parametrize(("stage", "failure", "message", "attempts"), [
    ("recovery", "connect", None, 1),
    ("first", "connect", "Could not connect", 3),
    ("first", "dns", "Could not resolve", 3),
    ("first", "timeout", "timed out", 3),
    ("painter", "connect", "Could not connect", 3),
    ("critic", "connect", "Could not connect", 3),
    ("critic", "deadline", "including retries", 1),
    ("first", 401, "HTTP 401", 1),
    ("first", 403, "HTTP 403", 1),
    ("first", 429, "HTTP 429", 3),
    ("first", 500, "HTTP 500", 3),
    ("first", 503, "HTTP 503", 3),
    ("first", "no-retries", "Could not connect", 1),
])
def test_network_failures_through_production_sdk(
    tmp_path: Path, capsys, stage: str, failure: str | int, message: str | None, attempts: int
) -> None:
    import socket
    from dataclasses import replace

    import httpx2
    from openai._base_client import AsyncAPIClient

    config = CONFIG
    if failure == "deadline":
        config = replace(config, network=replace(config.network, request_deadline=0.5))
    if failure == "no-retries":
        config = replace(config, network=replace(
            config.network, connect_timeout=7, read_timeout=44, write_timeout=20,
            pool_timeout=8, max_http_retries=0,
        ))
    initial = [draw("first", 10, "#FF0000"), reply("Red square."), critique("continue")]
    if stage == "recovery":
        sequence = [draw("first", 10, "#FF0000"), failure, reply("Red square."), critique("stop")]
    elif stage in {"painter", "critic"}:
        sequence = [*initial, draw("second", 30, "#0000FF")]
        if stage == "critic":
            sequence.append(reply("Blue square."))
        sequence += [failure] * attempts
    else:
        sequence = [failure] * attempts
    pending = iter(sequence)
    options = []
    sleeps = []
    secret = "Authorization: Bearer " + config.api_key

    async def send(client, request, **kwargs):
        options.append((request.extensions["timeout"], client.max_retries))
        response = next(pending)
        if response == "timeout":
            raise httpx2.ReadTimeout(secret, request=request)
        if response == "dns":
            try:
                raise socket.gaierror(socket.EAI_NONAME, secret)
            except socket.gaierror as cause:
                raise httpx2.ConnectError(secret, request=request) from cause
        if response in ("connect", "deadline", "no-retries"):
            raise httpx2.ConnectError(secret, request=request)
        if isinstance(response, int):
            return httpx2.Response(response, request=request, json={"error": {"message": secret}})
        return httpx2.Response(200, request=request, json=response.model_dump())

    async def backoff(_client, **options):
        sleeps.append(options)
        if failure == "deadline":
            await asyncio.Event().wait()

    with (
        patch("main.load_config", return_value=config),
        patch("sys.argv", [
            "main.py", "--subject", "Draw squares", "--output-dir", str(tmp_path),
            "--no-terminal-image",
        ]),
        patch.object(AsyncAPIClient, "_send_request", send),
        patch.object(AsyncAPIClient, "_sleep_for_retry", backoff),
    ):
        status = main.main()

    assert len(options) == len(sequence)
    network = config.network
    assert all(value == ({
        "connect": network.connect_timeout, "read": network.read_timeout,
        "write": network.write_timeout, "pool": network.pool_timeout,
    }, network.max_http_retries) for value in options)
    assert len(sleeps) == (1 if stage == "recovery" or failure == "deadline" else attempts - 1)
    directory, = tmp_path.iterdir()
    summary, records = read_run(directory)
    captured = capsys.readouterr()
    for path in directory.glob("conversation.*"):
        assert config.api_key not in path.read_text()
        assert "Authorization: Bearer" not in path.read_text()
    assert config.api_key not in (directory / "run_summary.json").read_text()
    assert config.api_key not in captured.out + captured.err
    assert records[-1]["termination_reason"] == summary["termination_reason"]
    if stage == "recovery":
        assert status == 0 and summary["termination_reason"] == "critic_stop"
        assert summary["tool_calls"]["total"] == summary["tool_calls"]["successful"] == 1
        assert not summary["partial_round"]
    else:
        assert status == 1 and summary["termination_reason"] == "error"
        assert message in summary["error"]
        assert summary["partial_round"]
        assert not summary["interrupted"]
        if failure in ("connect", "dns", "no-retries"):
            assert "HTTP 500" not in summary["error"]
        assert (directory / "partial.png").exists()
        if stage == "first":
            assert summary["completed_rounds"] == 0
            assert not (directory / "final.png").exists()
        else:
            assert summary["completed_rounds"] == 1
            assert summary["completed_painter_turns"] == (2 if stage == "critic" else 1)
            assert summary["tool_calls"]["total"] == summary["tool_calls"]["successful"] == 2
            assert (directory / "final.png").read_bytes() == (directory / "round_001.png").read_bytes()
            assert not (directory / "round_002.png").exists()
            with Image.open(directory / "final.png") as final, Image.open(directory / "partial.png") as partial:
                assert final.getpixel((34, 15)) == (255, 255, 255)
                assert partial.getpixel((34, 15)) == (0, 0, 255)
