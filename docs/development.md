# Development and standalone demonstrations

For installation and the production CLI, see the [main README](../README.md). Run these commands from the repository root with the virtual environment active. Generated fixtures under `outputs/` are local. On a fresh checkout, generate the house fixture with `python -m scripts.demo_painter --output outputs/painter_vision/house.png` before using the standalone Critic demo. The winter comparison also requires the earlier generated winter files at their original local paths. Give live demonstrations a new output path or output directory where supported if you want to retain an earlier result.

## Implementation milestones

- Initial work established runtime configuration, a Pillow-backed canvas, and text, tool, and vision smoke checks for the Lehmus integration.
- The standalone Painter added typed ADK function tools and live canvas perception. The standalone Critic added native structured output and schema validation.
- Native ADK orchestration connected both agents with one persistent canvas and feedback in session state. Later changes added Critic-controlled escalation, richer drawing primitives, and a production terminal interface with evaluated snapshots and transcripts.
- The current workflow adds comparative Critic images, request-level timeouts and retry handling, and a Painter-only coordinate reference.

## Offline demonstrations

```sh
python -m scripts.demo_canvas
python -m scripts.demo_advanced_canvas
python -m scripts.demo_terminal_renderer examples/sailboat-sunset.png
python -m pytest -q
```

The canvas demos produce deterministic geometry. The terminal demo uses the same ANSI renderer as the production CLI.

## Live development entry points

These require Lehmus credentials and university network or VPN access.

```sh
python -m scripts.smoke_test_model all
python -m scripts.demo_painter --subject "Draw a sailboat at sunset." --output outputs/local_demos/sailboat.png
python -m scripts.demo_painter_vision --output-dir outputs/local_demos/painter_vision
python -m scripts.demo_critic
python -m scripts.demo_workflow --max-rounds 5 --round-snapshots --output outputs/local_demos/workflow/final.png
```

- The smoke entry point also accepts `text`, `tool`, and `vision` separately. The tool check verifies the invocation and response for `multiply(17, 23)`. The vision check sends the actual generated two-shape PNG.
- The standalone Painter uses a 24-model-call limit. Its vision demo checks recognition and guided recoloring in separate sessions and compares exact pixels.
- The Critic demo evaluates blank, incomplete, and Painter-generated canvases in separate sessions. `python -m scripts.demo_critic --compare-winter` evaluates the two saved winter scenes with the same Critic.
- The workflow demo can save development snapshots after Painter turns. The production CLI saves the canvas each completed Critic turn evaluated.

Observed results and their limitations are in the [experimental record](experiments.md).
