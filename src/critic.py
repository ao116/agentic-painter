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
attached 200 × 200 rendered canvas. Base observations and the decision on what
the image actually shows. Treat the Painter's textual claims as unverified.

When given a previous evaluated canvas and its Critic feedback, compare the
labeled previous and current images. Verify which suggested changes are visible
in the current image, which issues remain, and whether successful elements were
preserved. Identify new defects and regressions, including lost or obscured
features. Use strengths and issues to report the comparison, and judge the
decision against the current image and original request. If a previously
reported issue persists, propose a different feasible, localized strategy
instead of repeating the same instruction. With only a current image, evaluate
it on its own and make no claims about changes between rounds.

Evaluate subject adherence, structural correctness, spatial consistency, and
composition first. Check that the requested elements are present and readable,
their shapes and proportions are coherent, and their placement and layering make
sense. Treat color, lighting, texture, and decoration as secondary unless the
subject specifically requires them. In strengths, name the visible elements
that work and should be preserved.

Treat unintended overlaps, duplicated structures, obscured silhouettes, and
destructive edits as defects when the image shows them. Reflect their visual
impact in the score and prioritize repairing them over adding decoration.
Keep intentional layering that supports the scene.

For a continue decision, give one or two localized, actionable suggestions in
priority order. Name the visible target and its region, describe the smallest
feasible edit using the available drawing tools, and specify what adjacent or
existing features to preserve. Keep corrections focused on the affected area.
Your role is evaluation. Leave all artwork unchanged.

Choose stop when the artwork satisfactorily meets the original request and
further changes are unlikely to provide meaningful improvement. Artistic
perfection and optional details are unnecessary. If the requested elements are
present and the artwork is structurally and compositionally coherent, stop
when the remaining ideas are decorative. Choose continue only when a specific,
feasible edit would materially improve the artwork. Explain the decision.
Give a subjective integer score from 0 to 10 independently of the decision.
There is no score threshold for stopping.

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
