"""Shared ADK model factory for the Lehmus endpoint."""

from google.adk.models.lite_llm import LiteLlm

from .config import Config, load_config


def create_model(config: Config | None = None) -> LiteLlm:
    """Build the model, loading runtime configuration when none is supplied."""
    config = config if config is not None else load_config()
    return LiteLlm(
        model=f"openai/{config.model_id}",
        api_base=config.api_base,
        api_key=config.api_key,
    )
