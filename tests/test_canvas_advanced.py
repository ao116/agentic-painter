from io import BytesIO

import pytest
from PIL import Image

from src.canvas import Canvas


def pixels(canvas: Canvas) -> Image.Image:
    with Image.open(BytesIO(canvas.to_png_bytes())) as image:
        assert (image.format, image.mode, image.size) == ("PNG", "RGB", (200, 200))
        return image.copy()


@pytest.mark.parametrize(("direction", "end", "middle"), [
    ("horizontal", (14, 10), (12, 10)), ("vertical", (10, 14), (10, 12)),
])
def test_gradient_endpoints_interpolation_and_bounds(
    direction: str, end: tuple[int, int], middle: tuple[int, int]
) -> None:
    canvas = Canvas()
    canvas.draw_gradient(10, 10, 14, 14, "#000000", "#FF8000", direction)
    with pixels(canvas) as image:
        assert image.getpixel((10, 10)) == (0, 0, 0)
        assert image.getpixel(end) == (255, 128, 0)
        assert image.getpixel(middle) == (128, 64, 0)
        assert image.getpixel((9, 10)) == image.getpixel((15, 14)) == (255, 255, 255)


def test_single_pixel_gradient_and_alpha() -> None:
    canvas = Canvas()
    canvas.fill_background("#0000FF")
    canvas.draw_gradient(0, 0, 0, 0, "#FF0000", "#FFFFFF", opacity=0.5)
    with pixels(canvas) as image:
        assert image.getpixel((0, 0)) == (128, 0, 127)
        assert image.getpixel((1, 0)) == (0, 0, 255)


def test_bezier_endpoints_and_stroke_continuity() -> None:
    canvas = Canvas()
    canvas.draw_bezier_curve([[10, 20], [35, 90], [75, 90], [100, 20]], "#FF0000", width=3)
    with pixels(canvas) as image:
        assert image.getpixel((10, 20)) == image.getpixel((100, 20)) == (255, 0, 0)
        assert image.getpixel((55, 72)) == (255, 0, 0)
        assert image.getpixel((55, 20)) == (255, 255, 255)
        assert all(any(image.getpixel((x, y)) == (255, 0, 0) for y in range(18, 75))
                   for x in range(10, 101))


def test_glow_falloff_compositing_and_edge_clipping() -> None:
    canvas = Canvas()
    canvas.fill_background("#0000FF")
    canvas.draw_glow(0, 0, 10, "#FF0000", opacity=0.5)
    with pixels(canvas) as image:
        assert image.getpixel((0, 0)) == (128, 0, 127)
        assert image.getpixel((5, 0)) == (32, 0, 223)
        assert image.getpixel((10, 0)) == image.getpixel((199, 199)) == (0, 0, 255)


def test_points_clip_and_blend_once_per_call() -> None:
    canvas, other = Canvas(), Canvas()
    canvas.fill_background("#000000")
    canvas.draw_points([[0, 0], [8, 8], [8, 8], [199, 199]], "#FF0000", radius=2, opacity=0.5)
    with pixels(canvas) as image, pixels(other) as independent:
        for point in [(0, 0), (0, 2), (8, 8), (199, 199)]:
            assert image.getpixel(point) == (128, 0, 0)
            assert independent.getpixel(point) == (255, 255, 255)
        assert image.getpixel((3, 0)) == (0, 0, 0)


@pytest.mark.parametrize(("method", "args"), [
    ("draw_line", (0, 0, 10, 10, "#FF0000")),
    ("draw_rectangle", (0, 0, 10, 10, "#FF0000")),
    ("draw_ellipse", (0, 0, 10, 10, "#FF0000")),
    ("draw_polygon", ([[0, 0], [10, 0], [5, 10]], "#FF0000")),
    ("draw_bezier_curve", ([[0, 0], [3, 3], [7, 7], [10, 10]], "#FF0000")),
])
def test_opacity_blends_against_existing_artwork(method: str, args: tuple) -> None:
    canvas = Canvas()
    canvas.fill_background("#0000FF")
    draw = getattr(canvas, method)
    before = canvas.to_png_bytes()
    draw(*args, opacity=0)
    assert canvas.to_png_bytes() == before
    draw(*args, opacity=0.5)
    with pixels(canvas) as image:
        assert image.getpixel((5, 5)) == (128, 0, 127)


@pytest.mark.parametrize(("method", "args"), [
    ("draw_gradient", (0, 0, 200, 10, "#FF0000", "#000000")),
    ("draw_gradient", (0, 0, 10, 10, "#FF0000", "#000000", "diagonal")),
    ("draw_gradient", (0, 0, 10, 10, "red", "#000000")),
    ("draw_bezier_curve", ([[0, 0]] * 3, "#FF0000")),
    ("draw_bezier_curve", ([[0, 0]] * 3 + [[0, 200]], "#FF0000")),
    ("draw_bezier_curve", ([[0, 0]] * 4, "#FF0000", 201)),
    ("draw_glow", (True, 0, 20, "#FF0000")),
    ("draw_glow", (0, 0, 201, "#FF0000")),
    ("draw_points", ([[5, 5]] * 101, "#FF0000")),
    ("draw_points", ([[0, 0], [200, 1]], "#FF0000")),
    ("draw_points", ([[0, 0]], "#FF0000", 21)),
    ("draw_points", ([[0, 0]], "#FF0000", 1, True)),
    ("draw_glow", (0, 0, 20, "#FF0000", float("nan"))),
    ("draw_rectangle", (0, 0, 10, 10, "#FF0000", 1.1)),
])
def test_advanced_validation_preserves_existing_pixels(method: str, args: tuple) -> None:
    canvas = Canvas()
    canvas.draw_rectangle(0, 0, 10, 10, "#123456")
    before = canvas.to_png_bytes()
    with pytest.raises(ValueError):
        getattr(canvas, method)(*args)
    assert canvas.to_png_bytes() == before
