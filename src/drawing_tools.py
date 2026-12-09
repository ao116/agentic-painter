"""Expose canvas operations as typed tools for ADK."""

from collections.abc import Callable

from .canvas import Canvas

DrawingResult = dict[str, bool | str]


def _draw(operation: Callable[..., None], *args: object) -> DrawingResult:
    try:
        operation(*args)
    except ValueError as error:
        return {"success": False, "error": str(error)}
    return {"success": True}


def create_drawing_tools(canvas: Canvas) -> list[Callable[..., DrawingResult]]:
    """Create five function tools bound to one canvas."""

    def draw_line(
        x1: int, y1: int, x2: int, y2: int, color: str, width: int = 1
    ) -> DrawingResult:
        """Draw a line between two points.

        Args:
            x1: Starting x-coordinate.
            y1: Starting y-coordinate.
            x2: Ending x-coordinate.
            y2: Ending y-coordinate.
            color: Line color in #RRGGBB format.
            width: Line thickness in pixels, from 1 to 200.
        """
        return _draw(canvas.draw_line, x1, y1, x2, y2, color, width)

    def draw_rectangle(x1: int, y1: int, x2: int, y2: int, color: str) -> DrawingResult:
        """Draw a filled rectangle.

        Args:
            x1: Left edge.
            y1: Top edge.
            x2: Right edge, greater than or equal to x1.
            y2: Bottom edge, greater than or equal to y1.
            color: Fill color in #RRGGBB format.
        """
        return _draw(canvas.draw_rectangle, x1, y1, x2, y2, color)

    def draw_ellipse(x1: int, y1: int, x2: int, y2: int, color: str) -> DrawingResult:
        """Draw a filled ellipse inside a bounding box.

        Args:
            x1: Left edge of the box.
            y1: Top edge of the box.
            x2: Right edge of the box, greater than or equal to x1.
            y2: Bottom edge of the box, greater than or equal to y1.
            color: Fill color in #RRGGBB format.
        """
        return _draw(canvas.draw_ellipse, x1, y1, x2, y2, color)

    def draw_polygon(points: list[list[int]], color: str) -> DrawingResult:
        """Draw a filled polygon.

        Args:
            points: At least three vertices in order, each an [x, y] integer pair.
            color: Fill color in #RRGGBB format.
        """
        return _draw(canvas.draw_polygon, points, color)

    def fill_background(color: str) -> DrawingResult:
        """Fill the entire canvas, overwriting all existing artwork.

        Args:
            color: Background color in #RRGGBB format.
        """
        return _draw(canvas.fill_background, color)

    return [draw_line, draw_rectangle, draw_ellipse, draw_polygon, fill_background]
