from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from src.canvas import Canvas


def test_new_canvas_is_white_rgb_png() -> None:
    canvas = Canvas()
    with Image.open(BytesIO(canvas.to_png_bytes())) as image:
        assert (image.format, image.mode, image.size) == ("PNG", "RGB", (200, 200))
        assert image.getextrema() == ((255, 255), (255, 255), (255, 255))


def test_drawing_persists_and_filling_overwrites() -> None:
    canvas = Canvas()
    canvas.fill_background("#f0f0f0")
    canvas.draw_rectangle(10, 10, 40, 40, "#FF0000")
    canvas.draw_ellipse(50, 50, 80, 80, "#0000ff")
    canvas.draw_polygon([[90, 90], [110, 90], [100, 110]], "#00FF00")
    canvas.draw_line(199, 199, 0, 199, "#000000", width=3)

    with Image.open(BytesIO(canvas.to_png_bytes())) as image:
        assert image.getpixel((0, 0)) == (240, 240, 240)
        assert image.getpixel((10, 10)) == (255, 0, 0)
        assert image.getpixel((40, 40)) == (255, 0, 0)
        assert image.getpixel((50, 50)) == (240, 240, 240)
        assert image.getpixel((65, 65)) == (0, 0, 255)
        assert image.getpixel((100, 100)) == (0, 255, 0)
        assert image.getpixel((0, 199)) == (0, 0, 0)
        assert image.getpixel((199, 199)) == (0, 0, 0)
        assert image.getpixel((100, 198)) == (0, 0, 0)

    canvas.fill_background("#123456")
    with Image.open(BytesIO(canvas.to_png_bytes())) as image:
        assert image.getextrema() == ((18, 18), (52, 52), (86, 86))


def test_canvases_are_independent() -> None:
    first, second = Canvas(), Canvas()
    original = second.to_png_bytes()
    first.draw_line(0, 0, 199, 0, "#000000")
    assert second.to_png_bytes() == original
    assert first.to_png_bytes() != original


def test_boundary_coordinates_and_maximum_width() -> None:
    canvas = Canvas()
    canvas.draw_rectangle(0, 0, 199, 199, "#FF0000")
    canvas.draw_line(0, 0, 199, 0, "#000000", width=200)
    with Image.open(BytesIO(canvas.to_png_bytes())) as image:
        assert image.getpixel((0, 0)) == (0, 0, 0)
        assert image.getpixel((199, 0)) == (0, 0, 0)
        assert image.getpixel((199, 199)) == (255, 0, 0)


@pytest.mark.parametrize(
    ("method", "args", "message"),
    [
        ("draw_line", (-1, 0, 10, 10, "#000000"), "x1 must be an integer"),
        ("draw_line", (0, 0, 200, 10, "#000000"), "x2 must be an integer"),
        ("draw_line", (0, 0, 10, True, "#000000"), "y2 must be an integer"),
        ("draw_line", (0, 1.5, 10, 10, "#000000"), "y1 must be an integer"),
        ("draw_rectangle", (10, 0, 0, 10, "#000000"), "Bounding box"),
        ("draw_ellipse", (0, 10, 10, 0, "#000000"), "Bounding box"),
        ("draw_ellipse", (0, 0, 10, 200, "#000000"), "y2 must be an integer"),
        ("draw_rectangle", (0, 0, 10, 10, "#abcd"), "Color must be"),
        ("draw_ellipse", (0, 0, 10, 10, "#12345G"), "Color must be"),
        ("draw_line", (0, 0, 10, 10, "red"), "Color must be"),
        ("draw_polygon", ([[0, 0], [1, 1], [1, 0]], "#00000000"), "Color must be"),
        ("fill_background", (None,), "Color must be"),
        ("fill_background", ("#000000\n",), "Color must be"),
        ("draw_polygon", ([[0, 0], [1, 1]], "#000000"), "at least three vertices"),
        ("draw_polygon", ([[0, 0], [1, 1], [2]], "#000000"), "vertex 2"),
        ("draw_polygon", ([[0, 0], [1, 1], (2, 2)], "#000000"), "vertex 2"),
        ("draw_polygon", ([[0, 0], [1, 1], [2, 3, 4]], "#000000"), "vertex 2"),
        ("draw_polygon", ([[0, 0], [1, 1], [True, 2]], "#000000"), "vertex 2 x"),
        ("draw_polygon", ([[0, 0], [1, 1], [2, 200]], "#000000"), "vertex 2 y"),
    ],
)
def test_invalid_arguments_preserve_existing_artwork(
    method: str, args: tuple, message: str
) -> None:
    canvas = Canvas()
    canvas.draw_line(0, 0, 10, 10, "#123456")
    original = canvas.to_png_bytes()
    with pytest.raises(ValueError, match=message):
        getattr(canvas, method)(*args)
    assert canvas.to_png_bytes() == original


@pytest.mark.parametrize("width", [0, -1, 201, True, 2.5])
def test_invalid_line_width_preserves_canvas(width: int) -> None:
    canvas = Canvas()
    original = canvas.to_png_bytes()
    with pytest.raises(ValueError, match="Line width must be an integer from 1 to 200"):
        canvas.draw_line(0, 0, 10, 10, "#000000", width)
    assert canvas.to_png_bytes() == original


def test_png_exports_preserve_independent_snapshots(tmp_path: Path) -> None:
    canvas = Canvas()
    canvas.draw_rectangle(0, 0, 10, 10, "#FF0000")
    snapshot = canvas.to_png_bytes()
    path = tmp_path / "nested" / "drawing.png"
    canvas.save_png(path)
    assert canvas.to_png_bytes() == snapshot

    canvas.fill_background("#000000")
    with Image.open(path) as saved, Image.open(BytesIO(snapshot)) as encoded:
        assert (saved.format, saved.mode, saved.size) == ("PNG", "RGB", (200, 200))
        assert saved.tobytes() == encoded.tobytes()
        assert saved.getpixel((0, 0)) == (255, 0, 0)
    with Image.open(BytesIO(canvas.to_png_bytes())) as current:
        assert current.getpixel((0, 0)) == (0, 0, 0)
