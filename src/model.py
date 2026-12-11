"""Shared ADK model factory for the Lehmus endpoint."""

import asyncio
import socket
from typing import Any

import httpx
import httpx2
import litellm
import openai
from google.adk.models.lite_llm import LiteLlm, LiteLLMClient

from .config import Config, load_config
from .execution import AgentExecutionError


def model_failure_message(error: Exception) -> str | None:
    """Classify a provider failure without exposing exception text or headers."""
    chain = []
    cause: BaseException | None = error
    while cause is not None and cause not in chain:
        chain.append(cause)
        cause = cause.__cause__ or cause.__context__

    if any(isinstance(item, socket.gaierror) for item in chain):
        return "Could not resolve the Lehmus hostname. Check the endpoint, DNS, and university VPN."
    if any(isinstance(item, (
        TimeoutError, litellm.Timeout, openai.APITimeoutError,
        httpx.TimeoutException, httpx2.TimeoutException,
    )) for item in chain):
        return "The Lehmus request timed out. Check the university VPN or adjust the network timeouts."
    if any(isinstance(item, (
        ConnectionError, litellm.APIConnectionError, openai.APIConnectionError,
        httpx.TransportError, httpx2.TransportError,
    )) for item in chain):
        return "Could not connect to Lehmus. Check your connection and university VPN."

    status = getattr(error, "status_code", None)
    if status == 401:
        return "Lehmus rejected authentication (HTTP 401). Check your API key."
    if status == 403:
        return "Lehmus denied access (HTTP 403). Check your permissions and university VPN."
    if status == 429:
        return "Lehmus rate limit reached (HTTP 429). Wait before starting a new run."
    if type(status) is int:
        if 500 <= status < 600:
            return f"Lehmus returned a server error (HTTP {status}). Try again later."
        return f"Lehmus rejected the request (HTTP {status}). Check the endpoint and model configuration."
    return None


class LehmusClient(LiteLLMClient):
    """Bound one LiteLLM completion, including SDK retries and their backoff."""

    def __init__(self, deadline: float) -> None:
        self.deadline = deadline

    async def acompletion(self, model: Any, messages: Any, tools: Any, **kwargs: Any) -> Any:
        deadline = asyncio.timeout(self.deadline)
        try:
            async with deadline:
                return await super().acompletion(model=model, messages=messages, tools=tools, **kwargs)
        except Exception as error:
            if deadline.expired():
                raise AgentExecutionError(
                    f"Lehmus request exceeded its {self.deadline:g}-second deadline, including retries. "
                    "Check the university VPN or adjust LEHMUS_REQUEST_DEADLINE."
                ) from None
            message = model_failure_message(error)
            if message is not None:
                raise AgentExecutionError(message) from None
            raise


def create_model(config: Config | None = None) -> LiteLlm:
    """Build the model, loading runtime configuration when none is supplied."""
    config = config if config is not None else load_config()
    network = config.network
    return LiteLlm(
        model=f"openai/{config.model_id}",
        api_base=config.api_base,
        api_key=config.api_key,
        timeout=httpx.Timeout(
            connect=network.connect_timeout, read=network.read_timeout,
            write=network.write_timeout, pool=network.pool_timeout,
        ),
        max_retries=network.max_http_retries,
        llm_client=LehmusClient(network.request_deadline),
    )
