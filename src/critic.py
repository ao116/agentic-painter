"""A read-only multimodal Critic and its structured feedback contract."""

from typing import Annotated, Literal, Self

from google.adk.agents import LlmAgent
from google.adk.models.base_llm import BaseLlm
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .canvas import Canvas
from .model import create_model
from .vision import create_canvas_vision_callback

FeedbackText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class CriticFeedback(BaseModel):
    """Visual assessment and an independent completion decision."""

    model_config = ConfigDict(extra="forbid")

    strengths: list[FeedbackText]
    issues: list[FeedbackText]
    suggestions: list[FeedbackText]
    score: int = Field(strict=True, ge=0, le=10)
    decision: Literal["continue", "stop"]
    reason: FeedbackText

    @model_validator(mode="after")
    def require_suggestions_to_continue(self) -> Self:
        if self.decision == "continue" and not self.suggestions:
            raise ValueError("A continue decision requires at least one actionable suggestion.")
        return self


CRITIC_INSTRUCTION = """You are an independent visual art critic reviewing the
Painter's digital artwork. Evaluate the original requested subject against the
attached 200 × 200 rendered canvas. Ground observations in visible pixels and
identify requested elements that are missing.

Assess subject adherence, composition and balance, proportions, color harmony
and contrast, layering and depth, lighting and atmosphere, meaningful details,
and unintended overlaps or artifacts. Identify visible strengths to preserve.

Prioritize one or two high-impact, localized improvements. Give specific and
feasible advice using the available primitives: geometric shapes, gradients,
Bézier strokes, opacity, glow, and grouped points. Refer to approximate
regions when helpful. Distinguish important corrections from optional stylistic
changes. Avoid unnecessary reconstruction, photorealism demands, and
pixel-perfect targets. Your role is evaluation. Leave all artwork unchanged.

Choose continue if meaningful improvements remain, and give actionable suggestions.
Choose stop when the requested subject is sufficiently developed, the composition
is coherent, and further changes offer little benefit. The score is a subjective
integer from 0 to 10 and has no termination threshold.
Explain the decision clearly.

Return only a JSON object with strengths, issues, and suggestions as arrays of
nonempty strings, score as an integer, decision as "continue" or "stop", and
reason as a nonempty string. For stop, issues and suggestions may be empty.
"""


def create_critic(canvas: Canvas, model: BaseLlm | None = None) -> LlmAgent:
    """Create a Critic that can see the supplied canvas and returns structured feedback."""
    return LlmAgent(
        name="Critic",
        description="Evaluates rendered artwork and suggests meaningful improvements.",
        model=model if model is not None else create_model(),
        instruction=CRITIC_INSTRUCTION,
        before_model_callback=create_canvas_vision_callback(canvas),
        output_schema=CriticFeedback,
    )
