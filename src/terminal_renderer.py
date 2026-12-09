"""Render a PNG with true-color ANSI half blocks, without changing its pixels."""

import os
import shutil
import sys
from pathlib import Path
from typing import TextIO

from PIL import Image


def render_image(image: Image.Image, width: int) -> str:
    """Render at most width columns, using one terminal row per two pixel rows."""
    if width < 1:
        raise ValueError("Terminal rendering width must be positive.")
    columns = min(width, image.width)
    pixel_rows = max(1, round(image.height * columns / image.width))
    scaled = image.convert("RGB").resize((columns, pixel_rows), Image.Resampling.LANCZOS)
    rows = []
    for y in range(0, pixel_rows, 2):
        cells = []
        for x in range(columns):
            r, g, b = scaled.getpixel((x, y))
            if y + 1 == pixel_rows:
                cells.append(f"\x1b[49;38;2;{r};{g};{b}m▀")
            else:
                br, bg, bb = scaled.getpixel((x, y + 1))
                cells.append(f"\x1b[38;2;{r};{g};{b};48;2;{br};{bg};{bb}m▀")
        rows.append("".join(cells) + "\x1b[0m")
    return "\n".join(rows)


def display_png(path: Path, *, width: int = 60, enabled: bool = True, stream: TextIO | None = None) -> None:
    """Display an image on a compatible terminal, otherwise print its path."""
    stream = sys.stdout if stream is None else stream
    term = os.environ.get("TERM", "").lower()
    encoding = stream.encoding or "ascii"
    compatible = (
        enabled and stream.isatty() and "NO_COLOR" not in os.environ
        and term not in {"", "dumb"}
        and (
            os.environ.get("COLORTERM", "").lower() in {"truecolor", "24bit"}
            or os.environ.get("TERM_PROGRAM") in {"Apple_Terminal", "iTerm.app", "vscode", "WezTerm"}
            or "direct" in term
        )
    )
    if compatible:
        try:
            "▀".encode(encoding)
        except UnicodeError:
            compatible = False
    if not compatible:
        print(f"Image saved to {path}", file=stream)
        return
    try:
        available = os.get_terminal_size(stream.fileno()).columns
    except (OSError, ValueError):
        available = shutil.get_terminal_size().columns
    with Image.open(path) as image:
        print(render_image(image, min(width, max(1, available - 1))), file=stream)
