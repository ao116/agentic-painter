"""Render and verify a deterministic sampler of the advanced drawing primitives."""

from pathlib import Path

from PIL import Image

from src.canvas import Canvas

OUTPUT = Path(__file__).resolve().parents[1] / "outputs" / "advanced_canvas_demo" / "primitives.png"


def main() -> None:
    canvas = Canvas()
    canvas.fill_background("#101827")
    canvas.draw_gradient(15, 15, 184, 70, "#17385F", "#7A4F9B", "horizontal")
    canvas.draw_bezier_curve([[23, 55], [72, 0], [120, 84], [174, 33]], "#9EFCDA", width=4)
    canvas.draw_rectangle(25, 100, 79, 156, "#EF6F61", opacity=0.65)
    canvas.draw_ellipse(49, 120, 105, 176, "#61A8EF", opacity=0.6)
    canvas.draw_glow(147, 133, 34, "#FFD788", opacity=0.85)
    canvas.draw_points([[115, 98], [146, 91], [171, 106], [164, 170], [128, 178]], "#F7F1DC", 2)
    canvas.save_png(OUTPUT)

    with Image.open(OUTPUT) as image:
        assert (image.format, image.mode, image.size) == ("PNG", "RGB", (200, 200))
        assert image.getpixel((15, 15)) == (23, 56, 95)
        assert image.getpixel((184, 15)) == (122, 79, 155)
        assert image.getpixel((174, 33)) == (158, 252, 218)
        assert image.getpixel((64, 139)) != image.getpixel((32, 110))
        assert image.getpixel((147, 133))[0] > image.getpixel((157, 133))[0] > 16
        assert image.getpixel((115, 98)) == (247, 241, 220)
    print(f"Verified the advanced canvas sampler at {OUTPUT}")


if __name__ == "__main__":
    main()
