# Agentic Painter

Agentic Painter is a university coursework project built with Google’s Agent Development Kit (ADK). It turns a natural-language request into artwork on a 200 × 200 RGB canvas. A Painter draws and refines the image, and a Critic evaluates the rendered result. Both use Gemma 4 31B through the University of Oulu’s OpenAI-compatible Lehmus AI endpoint.

## Main features

- Nine validated drawing tools, including gradients, Bézier curves, and radial glow.
- Visual feedback for both agents and a labeled coordinate grid for the Painter.
- Terminal previews after evaluated rounds, with a saved-image path fallback.
- Full-resolution round snapshots, conversation logs, and a run summary.

## Architecture

```mermaid
flowchart TD
    User["Drawing request"] --> CLI["Terminal CLI"]
    CLI --> Runner["ADK Runner and session state"]
    Runner --> Loop["Native ADK LoopAgent"]
    Loop --> Painter["Painter"]
    Painter --> Canvas["Persistent 200 × 200 RGB canvas"]
    Painter --> Critic["Critic"]
    Canvas -->|"Clean PNG and coordinate reference"| Painter
    Canvas -->|"Current PNG"| Critic
    Prior["Previous evaluated PNG and feedback, from round 2"] --> Critic
    Critic -->|"Validated feedback"| Decision{"Stop or round limit reached?"}
    Decision -->|"Continue within limit"| Loop
    Decision -->|"Yes"| Done["Run complete"]
    Critic --> Artifacts["Evaluated PNGs, terminal previews, and logs"]
    Done --> Artifacts
```

## Design decisions

- **Evaluator–Optimizer.** The Painter optimizes the artwork by calling drawing tools. The read-only Critic compares the result with the subject and suggests localized improvements. ADK session state carries the original subject and validated feedback into subsequent turns.
- **Native orchestration and a shared canvas.** Each request uses one ADK Runner invocation, one fresh session, and one persistent Pillow canvas. The native `LoopAgent` runs the Painter before the Critic each round.
- **Multimodal perception.** ADK injects request-local PNGs. The Painter receives the clean canvas and a separate coordinate reference with labels every 25 pixels and boundaries at 0 and 199. The reference stays out of saved artwork. The Critic receives the current clean image in Round 1. From Round 2 onward it receives the previous evaluated image, the current clean image being evaluated, and the previous validated feedback. It compares the images for implemented changes, regressions, and preserved features.
- **Structured feedback and termination.** The Critic returns strengths, issues, suggestions, a 0–10 score, a decision, and a reason. The schema requires suggestions for `continue`. ADK escalation ends the loop when the validated decision is `stop`. Otherwise normal completion occurs at the configured round limit, with a default and hard maximum of **30**. The score is subjective and has no programmatic effect on stopping.

**Optional safeguard.** `--max-model-calls` sets a separate invocation-wide budget shared by both agents. It is disabled by default. Exhausting it can interrupt a round and is reported as `model_call_limit`.

## Drawing tools

Coordinates are integers from 0 to 199, with the origin at the upper left. Colors use `#RRGGBB`. Where supported, opacity is between 0 and 1 and defaults to 1. Invalid arguments produce tool feedback before pixels change.

| Tool | Purpose |
| --- | --- |
| `draw_line` | Draw a stroke between two points with configurable width and opacity. |
| `draw_rectangle` | Fill an inclusive bounding box with optional opacity. |
| `draw_ellipse` | Fill an ellipse inside a bounding box with optional opacity. |
| `draw_polygon` | Fill a shape from at least three coordinate pairs with optional opacity. |
| `fill_background` | Overwrite the entire canvas with one color. |
| `draw_gradient` | Blend two colors horizontally or vertically in a bounding box. |
| `draw_bezier_curve` | Draw a cubic Bézier stroke from four control points. |
| `draw_glow` | Blend a radial glow with configurable radius and opacity. |
| `draw_points` | Draw up to 100 dots in one call with configurable radius and opacity. |

## Installation and configuration

Requires Python 3.11 or newer. [requirements.txt](requirements.txt) pins **`google-adk==2.14.1`** and **`litellm==1.109.1`**. It also declares Pillow, python-dotenv, and pytest without version pins.

**macOS and Linux**

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp -n .env.example .env
```

**Windows PowerShell**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Set `LEHMUS_API_KEY` in your local `.env`. The template provides `LEHMUS_API_BASE=https://api.lehmus-ai.oulu.fi/v1` and `LEHMUS_MODEL_ID=jwwqblcgkizlhxjjbkcp`. Process variables take precedence. Keep the key local and connect to the university network or VPN before running a live request.

## Usage

Run these commands from the repository root with the virtual environment active. In Windows PowerShell, you can use `.\.venv\Scripts\python.exe` in place of `python`.

```sh
python main.py
python main.py --subject "Draw a sailing boat during sunset with reflections on the water" --max-rounds 3
```

In interactive mode, enter a subject at **What would you like me to draw?** A new request starts a fresh run. Use `exit`, `quit`, or EOF to leave. Ctrl+C interrupts the active run. A compatible UTF-8 terminal with true color displays ANSI half-block previews. Redirected output, unsupported terminals, or `NO_COLOR` show saved paths.

## CLI arguments

| Argument | Behavior |
| --- | --- |
| `--subject TEXT` | Submit one request. Omit for interactive mode. |
| `--max-rounds N` | Round ceiling from 1 to 30. Defaults to 30. |
| `--max-model-calls N` | Optional positive invocation-wide budget. |
| `--output-dir PATH` | Root for unique run directories. Defaults to `outputs/runs/`. |
| `--terminal-width N` | Maximum preview width in columns. Defaults to 60. |
| `--no-terminal-image` | Display saved paths in place of image previews. |
| `--help` | Show command-line help without credentials. |

## Generated artifacts

Each request gets a unique directory. The grader can inspect clean, full-resolution artwork and trace how each round was produced.

| Artifact | Contents |
| --- | --- |
| `round_001.png`, `round_002.png`, … | One 200 × 200 RGB snapshot per evaluated round, including a stop round. |
| `final.png` | Last evaluated round, when one exists. |
| `partial.png` | Current canvas when a started round did not complete. |
| `conversation.jsonl` | Incrementally written observable messages, turn boundaries, drawing calls and responses, Critic feedback, image references, and outcome. |
| `conversation.md` | Human-readable transcript generated from JSONL. |
| `run_summary.json` | Round and tool totals, Critic decisions, duration, termination, errors, and artifact paths. |

The logs omit raw image payloads and model thought parts, and redact configured credentials and authorization text. Review transcripts before sharing them.

## Experimental results and observations

![Sunset sailboat with a glowing sun and reflections on blue water](examples/sailboat-sunset.png)

| Live run | Result |
| --- | --- |
| Sunset sailboat | Three completed rounds in 222.6 s. The Critic scored 6, 7, and 8 out of 10 and continued each time. The run reached `max_rounds`, with 45 successful tool calls and one failure. |
| House | The Critic returned `stop` at 10/10 after Round 1. ADK started no second Painter turn. |
| Final medieval castle | Four of five rounds completed in about 23 min 26 s. The Critic scored 4, 5, 7, and 5 out of 10. During Round 5 the connection was lost, and the CLI preserved the evaluated artwork, partial canvas, and logs. |
| Red sailboat timeout | Round 1 completed at 5/10 with `continue`. The Round 2 Painter timed out, and the run ended as `error` after 502.4 s total. The saved final image matches Round 1 byte-for-byte. The changed partial image, transcripts, and summary were also preserved. |

Visual improvement is not guaranteed. The advanced winter artwork had softer lighting and more layered aurora, but foreground trees obscured the cabin. The same Critic configuration scored the earlier and advanced winter images 6/10 and requested changes in both. In the [final castle experiment](docs/experiments.md#final-live-experiment--medieval-castle), the strongest image was Round 3. Round 4 preserved the castle but weakened the cliff and removed visible surf. See the [production experiment collection](examples/runs/README.md) for all nine runs, including their round images, transcripts, and summaries. The [experimental record](docs/experiments.md) explains the visual comparisons and historical results.

## Network reliability and failure handling

Environment variables below configure the SDK’s HTTP attempts. The deadline covers each non-streaming completion, including retry backoff. It can expire before all retries run.

| Setting | Default |
| --- | ---: |
| `LEHMUS_CONNECT_TIMEOUT` | 15 s |
| `LEHMUS_READ_TIMEOUT` | 120 s |
| `LEHMUS_WRITE_TIMEOUT` | 30 s |
| `LEHMUS_POOL_TIMEOUT` | 15 s |
| `LEHMUS_MAX_HTTP_RETRIES` | 2 additional attempts |
| `LEHMUS_REQUEST_DEADLINE` | 360 s |

Timeouts must be positive finite seconds. Set retries to zero to disable them. The SDK can retry transport failures, rate limits, and qualifying server errors. Retrying a model request does not replay a local drawing tool that already executed. The CLI distinguishes DNS, connection, timeout, authentication, rate-limit, and server failures. Check the university VPN for connectivity issues. If retries or the deadline are exhausted, the run ends as `error` and the CLI attempts to finalize the available artifacts.

## Testing

```sh
python -m pytest -q
```

**Latest verified result: 143 offline tests passed.** Coverage includes drawing and validation, multimodal request contents, comparative feedback, Critic stopping and round limits, terminal rendering, evaluated and partial artifacts, and mocked SDK retries and timeouts. For smoke tests and standalone commands, see the [development guide](docs/development.md).

## Known limitations and future improvements

- The grid provides spatial references, but live gains in coordinate accuracy and the latency cost of the extra image have not been measured.
- A per-completion deadline does not bound the full run. A Painter turn can continue making tool calls unless the optional budget is set.
- Recovery starts a new request. Saved artifacts support inspection, and the application currently has no resume or rollback feature.
- ADK 2.14.1 emits a deprecation warning for `LoopAgent`. The pinned release still provides the native orchestration used here.
