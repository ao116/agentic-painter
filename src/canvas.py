"""A persistent RGB canvas with validated geometric drawing operations."""

import re
from io import BytesIO
from math import ceil, dist, hypot
from pathlib import Path
from typing import Literal

from PIL import Image, ImageColor, ImageDraw

from .config import CANVAS_HEIGHT, CANVAS_WIDTH

MAX_POINTS = 100
_RGB_COLOR = re.compile(r"#[0-9a-fA-F]{6}")


def _validate_coordinate(name: str, value: int, limit: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < limit:
        raise ValueError(f"{name} must be an integer from 0 to {limit - 1}. Pixel indices start at zero.")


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


def _validate_size(name: str, value: int, maximum: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= maximum:
        raise ValueError(f"{name} must be an integer from 1 to {maximum}.")


def _alpha(opacity: float) -> int:
    if isinstance(opacity, bool) or not isinstance(opacity, (int, float)) or not 0 <= opacity <= 1:
        raise ValueError("Opacity must be a number from 0 to 1.")
    return round(opacity * 255)


def _rgba(color: str, opacity: float) -> tuple[int, int, int, int]:
    _validate_color(color)
    return (*ImageColor.getrgb(color), _alpha(opacity))


def _points(points: list[list[int]], label: str) -> list[tuple[int, int]]:
    vertices = []
    for index, point in enumerate(points):
        if not isinstance(point, list) or len(point) != 2:
            raise ValueError(f"{label} {index} must be a list of two integers.")
        x, y = point
        _validate_point(x, y, f"{label} {index} x", f"{label} {index} y")
        vertices.append((x, y))
    return vertices


class Canvas:
    """Own one white 200 × 200 RGB image and draw on it in place."""

    def __init__(self) -> None:
        self._image = Image.new("RGB", (CANVAS_WIDTH, CANVAS_HEIGHT), "#FFFFFF")
        self._draw = ImageDraw.Draw(self._image, "RGBA")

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
        self, x1: int, y1: int, x2: int, y2: int, color: str, width: int = 1, opacity: float = 1.0
    ) -> None:
        """Draw a line between two points, with the given width in pixels."""
        _validate_point(x1, y1, "x1", "y1")
        _validate_point(x2, y2, "x2", "y2")
        _validate_size("Line width", width, CANVAS_WIDTH)
        self._draw.line((x1, y1, x2, y2), fill=_rgba(color, opacity), width=width)

    def draw_rectangle(
        self, x1: int, y1: int, x2: int, y2: int, color: str, opacity: float = 1.0
    ) -> None:
        """Draw a filled rectangle within an inclusive bounding box."""
        _validate_box(x1, y1, x2, y2)
        self._draw.rectangle((x1, y1, x2, y2), fill=_rgba(color, opacity))

    def draw_ellipse(
        self, x1: int, y1: int, x2: int, y2: int, color: str, opacity: float = 1.0
    ) -> None:
        """Draw a filled ellipse within an inclusive bounding box."""
        _validate_box(x1, y1, x2, y2)
        self._draw.ellipse((x1, y1, x2, y2), fill=_rgba(color, opacity))

    def draw_polygon(self, points: list[list[int]], color: str, opacity: float = 1.0) -> None:
        """Draw a filled polygon from at least three [x, y] vertices."""
        if not isinstance(points, list) or len(points) < 3:
            raise ValueError("Polygon points must be a list of at least three vertices.")
        vertices = _points(points, "Polygon vertex")
        self._draw.polygon(vertices, fill=_rgba(color, opacity))

    def draw_gradient(
        self,
        x1: int,
        y1: int,
        x2: int,
        y2: int,
        start_color: str,
        end_color: str,
        direction: Literal["horizontal", "vertical"] = "vertical",
        opacity: float = 1.0,
    ) -> None:
        """Blend the two colors across an inclusive rectangle."""
        _validate_box(x1, y1, x2, y2)
        _validate_color(start_color)
        _validate_color(end_color)
        if direction not in ("horizontal", "vertical"):
            raise ValueError("Gradient direction must be horizontal or vertical.")
        alpha = _alpha(opacity)
        horizontal = direction == "horizontal"
        size = (x2 - x1 + 1, y2 - y1 + 1)
        steps = size[0] if horizontal else size[1]
        start, end = ImageColor.getrgb(start_color), ImageColor.getrgb(end_color)
        strip = Image.new("RGB", (steps, 1) if horizontal else (1, steps))
        strip.putdata([
            tuple(round(a + (b - a) * index / max(1, steps - 1)) for a, b in zip(start, end))
            for index in range(steps)
        ])
        patch = strip.resize(size, Image.Resampling.NEAREST)
        self._image.paste(patch, (x1, y1), Image.new("L", size, alpha))

    def draw_bezier_curve(
        self, points: list[list[int]], color: str, width: int = 1, opacity: float = 1.0
    ) -> None:
        """Draw a cubic Bézier from four control points, with rounded stroke joins."""
        if not isinstance(points, list) or len(points) != 4:
            raise ValueError("Bézier points must be a list of exactly four control points.")
        control = _points(points, "Bézier control point")
        _validate_color(color)
        _validate_size("Curve width", width, CANVAS_WIDTH)
        alpha = _alpha(opacity)
        # Control-polygon length bounds the curve length and the sample count.
        steps = max(1, ceil(sum(dist(a, b) for a, b in zip(control, control[1:]))))
        samples = []
        for index in range(steps + 1):
            t = index / steps
            u = 1 - t
            weights = (u**3, 3 * u**2 * t, 3 * u * t**2, t**3)
            samples.append(tuple(
                round(sum(weight * value for weight, value in zip(weights, axis)))
                for axis in zip(*control)
            ))
        mask = Image.new("L", self._image.size)
        brush = ImageDraw.Draw(mask)
        brush.line(samples, fill=alpha, width=width, joint="curve")
        # A degenerate curve still draws its coincident endpoint.
        if all(sample == samples[0] for sample in samples):
            x, y = samples[0]
            radius = width // 2
            brush.ellipse((x - radius, y - radius, x + width - radius - 1,
                           y + width - radius - 1), fill=alpha)
        self._image.paste(color, (0, 0), mask)

    def draw_glow(
        self, x: int, y: int, radius: int, color: str, opacity: float = 1.0
    ) -> None:
        """Blend a radial glow into RGB pixels with a smooth falloff."""
        _validate_point(x, y, "Glow center x", "Glow center y")
        _validate_size("Glow radius", radius, CANVAS_WIDTH)
        _validate_color(color)
        alpha = _alpha(opacity)
        left, top = max(0, x - radius), max(0, y - radius)
        right, bottom = min(CANVAS_WIDTH, x + radius + 1), min(CANVAS_HEIGHT, y + radius + 1)
        mask = Image.new("L", (right - left, bottom - top))
        mask.putdata([
            round(alpha * max(0, 1 - hypot(px - x, py - y) / radius) ** 2)
            for py in range(top, bottom) for px in range(left, right)
        ])
        self._image.paste(color, (left, top), mask)

    def draw_points(
        self, points: list[list[int]], color: str, radius: int = 1, opacity: float = 1.0
    ) -> None:
        """Draw up to 100 filled dots at the supplied positions."""
        if not isinstance(points, list) or not 1 <= len(points) <= MAX_POINTS:
            raise ValueError(f"Points must be a list of 1 to {MAX_POINTS} coordinate pairs.")
        centers = _points(points, "Point")
        _validate_size("Point radius", radius, 20)
        _validate_color(color)
        alpha = _alpha(opacity)
        mask = Image.new("L", self._image.size)
        brush = ImageDraw.Draw(mask)
        for x, y in centers:
            brush.ellipse((x - radius, y - radius, x + radius, y + radius), fill=alpha)
        self._image.paste(color, (0, 0), mask)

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
