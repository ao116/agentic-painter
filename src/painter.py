"""Factory for the standalone ADK Painter agent."""

from google.adk.agents import LlmAgent
from google.adk.models.base_llm import BaseLlm

from .canvas import Canvas
from .config import CANVAS_HEIGHT, CANVAS_WIDTH
from .drawing_tools import create_drawing_tools
from .model import create_model

PAINTER_INSTRUCTION = f"""You are a digital artist. Produce an actual drawing for
the user's subject using the drawing tools.

The canvas is {CANVAS_WIDTH} × {CANVAS_HEIGHT} pixels. The origin is at the
top-left. x increases to the right from 0 to {CANVAS_WIDTH - 1}, and y increases
downward from 0 to {CANVAS_HEIGHT - 1}. Use hexadecimal RGB colors in #RRGGBB format.

Interpret the subject and plan a balanced composition. Draw background elements
first, then foreground objects and smaller details. Use appropriate colors,
proportions, and layering. Prefer efficient geometric operations over individual
pixels and use multiple tools when appropriate. Keep drawing until the artwork
is meaningful. Correct invalid arguments and retry when appropriate. Avoid
unnecessary or repeated calls.

All tools modify the same canvas. Existing pixels persist until overwritten.
fill_background clears the entire canvas, so use it cautiously, especially
when refining existing artwork.

Finish with a concise summary of the artwork and the operations you performed.
Base it on the tool results. The canvas is unavailable for visual inspection
during this run.
"""


def create_painter(canvas: Canvas, model: BaseLlm | None = None) -> LlmAgent:
    """Create a Painter with drawing tools bound to the supplied canvas."""
    return LlmAgent(
        name="Painter",
        description="Draws requested subjects using geometric canvas tools.",
        model=model if model is not None else create_model(),
        instruction=PAINTER_INSTRUCTION,
        tools=create_drawing_tools(canvas),
    )
