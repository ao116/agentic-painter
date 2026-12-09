"""Expose canvas operations as typed tools for ADK."""

from collections.abc import Callable
from typing import Literal

from .canvas import Canvas

DrawingResult = dict[str, bool | str]


def _draw(operation: Callable[..., None], *args: object) -> DrawingResult:
    try:
        operation(*args)
    except ValueError as error:
        return {"success": False, "error": str(error)}
    return {"success": True}


def create_drawing_tools(canvas: Canvas) -> list[Callable[..., DrawingResult]]:
    """Create function tools bound to one canvas."""

    def draw_line(
        x1: int, y1: int, x2: int, y2: int, color: str, width: int = 1, opacity: float = 1.0
    ) -> DrawingResult:
        """Draw a line between two points.

        Args:
            x1: Starting x-coordinate.
            y1: Starting y-coordinate.
            x2: Ending x-coordinate.
            y2: Ending y-coordinate.
            color: Line color in #RRGGBB format.
            width: Line thickness in pixels, from 1 to 200.
            opacity: Blend fraction from 0 to 1.
        """
        return _draw(canvas.draw_line, x1, y1, x2, y2, color, width, opacity)

    def draw_rectangle(
        x1: int, y1: int, x2: int, y2: int, color: str, opacity: float = 1.0
    ) -> DrawingResult:
        """Draw a filled rectangle.

        Args:
            x1: Left edge.
            y1: Top edge.
            x2: Right edge, greater than or equal to x1.
            y2: Bottom edge, greater than or equal to y1.
            color: Fill color in #RRGGBB format.
            opacity: Blend fraction from 0 to 1.
        """
        return _draw(canvas.draw_rectangle, x1, y1, x2, y2, color, opacity)

    def draw_ellipse(
        x1: int, y1: int, x2: int, y2: int, color: str, opacity: float = 1.0
    ) -> DrawingResult:
        """Draw a filled ellipse inside a bounding box.

        Args:
            x1: Left edge of the box.
            y1: Top edge of the box.
            x2: Right edge of the box, greater than or equal to x1.
            y2: Bottom edge of the box, greater than or equal to y1.
            color: Fill color in #RRGGBB format.
            opacity: Blend fraction from 0 to 1.
        """
        return _draw(canvas.draw_ellipse, x1, y1, x2, y2, color, opacity)

    def draw_polygon(points: list[list[int]], color: str, opacity: float = 1.0) -> DrawingResult:
        """Draw a filled polygon.

        Args:
            points: At least three vertices in order, each an [x, y] integer pair.
            color: Fill color in #RRGGBB format.
            opacity: Blend fraction from 0 to 1.
        """
        return _draw(canvas.draw_polygon, points, color, opacity)

    def fill_background(color: str) -> DrawingResult:
        """Fill the entire canvas, overwriting all existing artwork.

        Args:
            color: Background color in #RRGGBB format.
        """
        return _draw(canvas.fill_background, color)

    def draw_gradient(
        x1: int,
        y1: int,
        x2: int,
        y2: int,
        start_color: str,
        end_color: str,
        direction: Literal["horizontal", "vertical"] = "vertical",
        opacity: float = 1.0,
    ) -> DrawingResult:
        """Blend two colors over an inclusive rectangle.

        Args:
            x1: Left edge from 0 to 199.
            y1: Top edge from 0 to 199.
            x2: Right edge from x1 to 199.
            y2: Bottom edge from y1 to 199.
            start_color: Left or top color in #RRGGBB format.
            end_color: Right or bottom color in #RRGGBB format.
            direction: Horizontal for left to right, vertical for top to bottom.
            opacity: Blend fraction from 0 to 1.
        """
        return _draw(canvas.draw_gradient, x1, y1, x2, y2, start_color, end_color, direction, opacity)

    def draw_bezier_curve(
        points: list[list[int]], color: str, width: int = 1, opacity: float = 1.0
    ) -> DrawingResult:
        """Draw a continuous cubic Bézier stroke.

        Args:
            points: Four integer [x, y] pairs from 0 to 199 in order:
                start, first handle, second handle, end.
            color: Stroke color in #RRGGBB format.
            width: Stroke thickness from 1 to 200 pixels.
            opacity: Blend fraction from 0 to 1.
        """
        return _draw(canvas.draw_bezier_curve, points, color, width, opacity)

    def draw_glow(
        x: int, y: int, radius: int, color: str, opacity: float = 1.0
    ) -> DrawingResult:
        """Blend a soft radial glow into the existing image, clipped at the canvas edges.

        Args:
            x: Center x-coordinate from 0 to 199.
            y: Center y-coordinate from 0 to 199.
            radius: Falloff radius from 1 to 200 pixels.
            color: Glow color in #RRGGBB format.
            opacity: Center blend fraction from 0 to 1.
        """
        return _draw(canvas.draw_glow, x, y, radius, color, opacity)

    def draw_points(
        points: list[list[int]], color: str, radius: int = 1, opacity: float = 1.0
    ) -> DrawingResult:
        """Draw several filled dots in one call, clipped at the canvas edges.

        Args:
            points: One to 100 integer [x, y] pairs, with coordinates from 0 to 199.
            color: Dot color in #RRGGBB format.
            radius: Dot radius from 1 to 20 pixels.
            opacity: Blend fraction from 0 to 1.
        """
        return _draw(canvas.draw_points, points, color, radius, opacity)

    return [
        draw_line, draw_rectangle, draw_ellipse, draw_polygon, fill_background,
        draw_gradient, draw_bezier_curve, draw_glow, draw_points,
    ]
