from pathlib import Path

import pytest

from src.config import load_config


@pytest.fixture
def env_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    for name in ("LEHMUS_API_KEY", "LEHMUS_API_BASE", "LEHMUS_MODEL_ID"):
        monkeypatch.delenv(name, raising=False)
    return tmp_path / ".env"


def test_loads_process_environment(
    monkeypatch: pytest.MonkeyPatch, env_file: Path
) -> None:
    monkeypatch.setenv("LEHMUS_API_KEY", "test-key")
    monkeypatch.setenv("LEHMUS_API_BASE", "https://example.test/v1")
    monkeypatch.setenv("LEHMUS_MODEL_ID", "test-model")

    config = load_config(env_file)

    assert config.api_key == "test-key"
    assert config.api_base == "https://example.test/v1"
    assert config.model_id == "test-model"
    assert "test-key" not in repr(config)
    assert (config.canvas_width, config.canvas_height) == (200, 200)
    assert config.max_rounds == 30


def test_loads_dotenv_with_process_environment_precedence(
    monkeypatch: pytest.MonkeyPatch, env_file: Path
) -> None:
    monkeypatch.setenv("LEHMUS_API_KEY", "process-key")
    env_file.write_text(
        "LEHMUS_API_KEY=file-key\nLEHMUS_MODEL_ID=file-model\n", encoding="utf-8"
    )

    config = load_config(env_file)

    assert config.api_key == "process-key"
    assert config.model_id == "file-model"
    assert config.api_base == "https://api.lehmus-ai.oulu.fi/v1"


@pytest.mark.parametrize("api_key", [None, "   ", "your_api_key_here"])
def test_rejects_missing_or_placeholder_key(
    monkeypatch: pytest.MonkeyPatch, env_file: Path, api_key: str | None
) -> None:
    if api_key is not None:
        monkeypatch.setenv("LEHMUS_API_KEY", api_key)

    with pytest.raises(ValueError, match="Set LEHMUS_API_KEY to a valid Lehmus API key"):
        load_config(env_file)
