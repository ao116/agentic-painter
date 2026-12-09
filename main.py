"""Initialize Agentic Painter."""

from src.config import load_config


def main() -> None:
    try:
        config = load_config()
    except ValueError as error:
        raise SystemExit(str(error)) from None

    print(
        f"Agentic Painter initialized with a {config.canvas_width} × "
        f"{config.canvas_height} canvas and a {config.max_rounds}-round limit."
    )


if __name__ == "__main__":
    main()
