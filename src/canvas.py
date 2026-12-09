"""A persistent RGB canvas with validated geometric drawing operations."""

import re
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw

from .config import CANVAS_HEIGHT, CANVAS_WIDTH

_RGB_COLOR = re.compile(r"#[0-9a-fA-F]{6}")


def _validate_coordinate(name: str, value: int, limit: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < limit:
        raise ValueError(f"{name} must be an integer from 0 to {limit - 1}.")


def _validate_point(x: int, y: int, x_name: str, y_name: str) -> None:
    _validate_coordinate(x_name, x, CANVAS_WIDTH)
    _validate_coordinate(y_name, y, CANVAS_HEIGHT)


def _validate_box(x1: int, y1: int, x2: int, y2: int) -> None:
    _validate_point(x1, y1, "x1", "y1")
    _validate_point(x2, y2, "x2", "y2")
    if x1 > x2 or y1 > y2:
        raise ValueError("Bounding box must have x1 <= x2 and y1 <= y2.")


def _validate_color(color: str) -> None:
    if not isinstance(color, str) or not _RGB_COLOR.fullmatch(color):
        raise ValueError("Color must be a hexadecimal RGB string in #RRGGBB format.")


class Canvas:
    """Own one white 200 × 200 RGB image and draw on it in place."""

    def __init__(self) -> None:
        self._image = Image.new("RGB", (CANVAS_WIDTH, CANVAS_HEIGHT), "#FFFFFF")
        self._draw = ImageDraw.Draw(self._image)

    @classmethod
    def from_png(cls, path: str | Path) -> "Canvas":
        """Load a 200 × 200 RGB PNG into an independent canvas."""
        with Image.open(path) as image:
            if (
                image.format != "PNG"
                or image.mode != "RGB"
                or image.size != (CANVAS_WIDTH, CANVAS_HEIGHT)
            ):
                raise ValueError(f"Expected a {CANVAS_WIDTH} × {CANVAS_HEIGHT} RGB PNG.")
            canvas = cls()
            canvas._image.paste(image)
        return canvas

    def draw_line(
        self, x1: int, y1: int, x2: int, y2: int, color: str, width: int = 1
    ) -> None:
        """Draw a line between two points, with the given width in pixels."""
        _validate_point(x1, y1, "x1", "y1")
        _validate_point(x2, y2, "x2", "y2")
        _validate_color(color)
        if isinstance(width, bool) or not isinstance(width, int) or not 1 <= width <= CANVAS_WIDTH:
            raise ValueError(f"Line width must be an integer from 1 to {CANVAS_WIDTH}.")
        self._draw.line((x1, y1, x2, y2), fill=color, width=width)

    def draw_rectangle(self, x1: int, y1: int, x2: int, y2: int, color: str) -> None:
        """Draw a filled rectangle within an inclusive bounding box."""
        _validate_box(x1, y1, x2, y2)
        _validate_color(color)
        self._draw.rectangle((x1, y1, x2, y2), fill=color)

    def draw_ellipse(self, x1: int, y1: int, x2: int, y2: int, color: str) -> None:
        """Draw a filled ellipse within an inclusive bounding box."""
        _validate_box(x1, y1, x2, y2)
        _validate_color(color)
        self._draw.ellipse((x1, y1, x2, y2), fill=color)

    def draw_polygon(self, points: list[list[int]], color: str) -> None:
        """Draw a filled polygon from at least three [x, y] vertices."""
        if not isinstance(points, list) or len(points) < 3:
            raise ValueError("Polygon points must be a list of at least three vertices.")
        vertices = []
        for index, point in enumerate(points):
            if not isinstance(point, list) or len(point) != 2:
                raise ValueError(f"Polygon vertex {index} must be a list of two integers.")
            x, y = point
            _validate_point(x, y, f"Polygon vertex {index} x", f"Polygon vertex {index} y")
            vertices.append((x, y))
        _validate_color(color)
        self._draw.polygon(vertices, fill=color)

    def fill_background(self, color: str) -> None:
        """Overwrite all existing artwork. Typically used to initialize a scene."""
        _validate_color(color)
        self._image.paste(color, (0, 0, CANVAS_WIDTH, CANVAS_HEIGHT))

    def save_png(self, path: str | Path) -> None:
        """Save the current image as a PNG, creating parent directories as needed."""
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        self._image.save(destination, format="PNG")

    def to_png_bytes(self) -> bytes:
        """Encode the current image as PNG bytes."""
        with BytesIO() as buffer:
            self._image.save(buffer, format="PNG")
            return buffer.getvalue()
