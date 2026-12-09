"""Display an existing PNG in the terminal without contacting a model."""

import argparse
from pathlib import Path

from src.terminal_renderer import display_png


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("png", type=Path)
    parser.add_argument("--terminal-width", type=int, default=60)
    parser.add_argument("--no-terminal-image", action="store_true")
    args = parser.parse_args()
    if args.terminal_width < 1:
        parser.error("--terminal-width must be positive")
    if not args.png.is_file():
        parser.error("PNG file does not exist")
    display_png(args.png, width=args.terminal_width, enabled=not args.no_terminal_image)


if __name__ == "__main__":
    main()
