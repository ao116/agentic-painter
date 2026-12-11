"""Attach a fresh canvas snapshot to an outgoing ADK model request."""

from collections.abc import Callable
from io import BytesIO

from google.adk.agents.callback_context import CallbackContext
from google.adk.agents.llm_agent import BeforeModelCallback
from google.adk.models.llm_request import LlmRequest
from google.genai import types
from PIL import Image, ImageDraw, ImageFont

from .canvas import Canvas

PREVIOUS_CANVAS_LABEL = "Previous round’s evaluated canvas (200 × 200 pixels):"
CANVAS_LABEL = "Current rendered canvas (200 × 200 pixels):"
GRID_LABEL = (
    "Coordinate grid — spatial reference only. The border marks 0 and 199 on both "
    "axes. The grid and labels are overlays, separate from the artwork:"
)


def render_coordinate_grid(png: bytes) -> bytes:
    """Add coordinate guides to a copy of the PNG, with labels in the margins."""
    margin = 30
    with Image.open(BytesIO(png)) as source:
        width, height = source.size
        reference = Image.new("RGB", (width + 2 * margin, height + 2 * margin), "#F5F5F5")
        reference.paste(source, (margin, margin))

    draw = ImageDraw.Draw(reference, "RGBA")
    font = ImageFont.load_default(size=10)
    right, bottom = margin + width - 1, margin + height - 1
    for x in range(25, width - 1, 25):
        draw.line((margin + x, margin, margin + x, bottom), fill=(0, 0, 0, 100))
        draw.line((margin + x + 1, margin, margin + x + 1, bottom), fill=(255, 255, 255, 110))
    for y in range(25, height - 1, 25):
        draw.line((margin, margin + y, right, margin + y), fill=(0, 0, 0, 100))
        draw.line((margin, margin + y + 1, right, margin + y + 1), fill=(255, 255, 255, 110))
    draw.rectangle((margin, margin, right, bottom), outline="#0088A8")

    draw.text((10, 10), "x / y", font=font, fill="#181818")
    for x in (*range(0, width - 1, 25), width - 1):
        draw.text((margin + x, margin - 10), str(x), anchor="mm", font=font, fill="#181818")
    for y in (*range(0, height - 1, 25), height - 1):
        draw.text((margin - 5, margin + y), str(y), anchor="rm", font=font, fill="#181818")

    with BytesIO() as buffer:
        reference.save(buffer, format="PNG")
        return buffer.getvalue()


class _CanvasSnapshot(types.Content):
    """Mark request-local content so a repeated callback can replace it."""


def create_canvas_vision_callback(
    canvas: Canvas,
    *,
    previous_snapshot: Callable[[], bytes | None] | None = None,
    include_grid: bool = False,
) -> BeforeModelCallback:
    """Attach optional reference images before the clean current PNG."""

    def attach_canvas(callback_context: CallbackContext, llm_request: LlmRequest) -> None:
        parts = []
        previous = previous_snapshot() if previous_snapshot is not None else None
        if previous is not None:
            parts.extend([
                types.Part.from_text(text=PREVIOUS_CANVAS_LABEL),
                types.Part.from_bytes(data=previous, mime_type="image/png"),
            ])
        current = canvas.to_png_bytes()
        if include_grid:
            parts.extend([
                types.Part.from_text(text=GRID_LABEL),
                types.Part.from_bytes(data=render_coordinate_grid(current), mime_type="image/png"),
            ])
        parts.extend([
            types.Part.from_text(text=CANVAS_LABEL),
            types.Part.from_bytes(data=current, mime_type="image/png"),
        ])
        snapshot = _CanvasSnapshot(role="user", parts=parts)
        # Append after all tool results, leaving their order and content intact.
        llm_request.contents = [
            content for content in llm_request.contents if not isinstance(content, _CanvasSnapshot)
        ] + [snapshot]

    return attach_canvas
