"""Save a deterministic demonstration of the canvas drawing operations."""

from pathlib import Path

from src.canvas import Canvas


def main() -> None:
    output = Path(__file__).resolve().parents[1] / "outputs" / "canvas_demo" / "demo.png"
    canvas = Canvas()
    canvas.fill_background("#F7F2E9")
    canvas.draw_rectangle(22, 24, 77, 78, "#3466A7")
    canvas.draw_ellipse(112, 24, 171, 83, "#D95143")
    canvas.draw_polygon([[50, 106], [20, 160], [81, 160]], "#DDA331")
    canvas.draw_line(111, 158, 171, 109, "#277D67", width=8)
    canvas.save_png(output)
    print(f"Saved canvas demonstration to {output}")


if __name__ == "__main__":
    main()
