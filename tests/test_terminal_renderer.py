from io import StringIO
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from src.terminal_renderer import display_png, render_image


class Terminal(StringIO):
    encoding = "utf-8"

    def isatty(self) -> bool:
        return True


def test_true_color_pairs_odd_height_and_resets() -> None:
    with Image.new("RGB", (1, 3)) as image:
        image.putdata([(1, 2, 3), (4, 5, 6), (7, 8, 9)])
        before = image.tobytes()
        assert render_image(image, 1).splitlines() == [
            "\x1b[38;2;1;2;3;48;2;4;5;6m▀\x1b[0m",
            "\x1b[49;38;2;7;8;9m▀\x1b[0m",
        ]
        assert image.tobytes() == before


def test_width_and_aspect_ratio() -> None:
    with Image.new("RGB", (8, 12)) as image:
        lines = render_image(image, 4).splitlines()
        assert len(lines) == 3
        assert all(line.count("▀") == 4 for line in lines)


def test_tty_width_and_fallbacks(tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "image.png"
    with Image.new("RGB", (10, 10)) as image:
        image.save(path)
    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.setenv("COLORTERM", "truecolor")
    monkeypatch.delenv("NO_COLOR", raising=False)
    tty = Terminal()
    with patch("src.terminal_renderer.shutil.get_terminal_size", return_value=type("Size", (), {"columns": 5})()):
        display_png(path, width=8, stream=tty)
    assert tty.getvalue().splitlines()[0].count("▀") == 4
    for target, enabled in ((Terminal(), False), (StringIO(), True)):
        display_png(path, enabled=enabled, stream=target)
        assert target.getvalue() == f"Image saved to {path}\n"
    monkeypatch.setenv("NO_COLOR", "")
    tty = Terminal()
    display_png(path, stream=tty)
    assert tty.getvalue() == f"Image saved to {path}\n"
