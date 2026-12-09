"""Attach a fresh canvas snapshot to an outgoing ADK model request."""

from google.adk.agents.callback_context import CallbackContext
from google.adk.agents.llm_agent import BeforeModelCallback
from google.adk.models.llm_request import LlmRequest
from google.genai import types

from .canvas import Canvas

CANVAS_LABEL = "Current rendered canvas (200 × 200 pixels):"


class _CanvasSnapshot(types.Content):
    """Mark request-local content so a repeated callback can replace it."""


def create_canvas_vision_callback(canvas: Canvas) -> BeforeModelCallback:
    """Bind the canvas to a before-model callback without changing session history."""

    def attach_canvas(callback_context: CallbackContext, llm_request: LlmRequest) -> None:
        snapshot = _CanvasSnapshot(
            role="user",
            parts=[
                types.Part.from_text(text=CANVAS_LABEL),
                types.Part.from_bytes(data=canvas.to_png_bytes(), mime_type="image/png"),
            ],
        )
        # Append after all tool results, leaving their order and content intact.
        llm_request.contents = [
            content for content in llm_request.contents if not isinstance(content, _CanvasSnapshot)
        ] + [snapshot]

    return attach_canvas
