# Agentic Painter

Agentic Painter is a university coursework project using Google's Agent Development Kit (ADK). The current implementation includes runtime configuration, a startup command, an ADK model factory, capability smoke tests, a persistent digital canvas, and standalone Painter and Critic agents with visual canvas access.

## Architecture

The standalone Painter uses drawing tools to modify a 200 × 200 pixel canvas. The standalone Critic inspects the rendered image and gives actionable feedback. ADK runs the two agents in a fixed-order loop. The Critic controls early termination, and the workflow has a 30-round maximum. Both agents use Gemma 4 31B through the University of Oulu's OpenAI-compatible Lehmus AI endpoint.

## Setup

Use Python 3.11 or newer. From the project root on macOS or Linux, run:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Set `LEHMUS_API_KEY` in `.env` to your Lehmus API key. The example supplies the Lehmus endpoint in `LEHMUS_API_BASE` and the model identifier in `LEHMUS_MODEL_ID`. Process environment variables take precedence over `.env`. Keep your key in your local environment.

## Running checks

The production command starts an interactive drawing session using local settings. The offline unit tests use simulated credentials and mock the LiteLLM transport, so they run without university network access.

```sh
python main.py
python -m pytest
```

The live smoke tests require a real Lehmus API key and access to the university network or VPN. Run them explicitly from the project root:

```sh
python -m scripts.smoke_test_model text
python -m scripts.smoke_test_model tool
python -m scripts.smoke_test_model vision
python -m scripts.smoke_test_model all
```

Each check creates a fresh ADK `LlmAgent` and in-memory session. The ADK `Runner` sends messages through ADK's `LiteLlm` adapter, which routes the configured `openai/<model-id>` to Lehmus's OpenAI-compatible API base.

- **Text** checks for the one-word response `Helsinki`.
- **Tool** checks for the ADK function call, its arguments, the matching tool response containing `391`, and the final agent reply.
- **Vision** saves a fixture at `outputs/smoke_tests/sample.png` and sends the saved PNG bytes in an inline image part. The check looks for both shapes with their matching colors and positions. If the check flags equivalent wording, compare the printed response with the PNG.

The offline suite verifies the factory settings, a mocked two-turn tool exchange through ADK, and exact PNG byte forwarding to LiteLLM.

### Recorded live results

The live Lehmus smoke tests passed through ADK and LiteLLM.

- **Text** returned “Helsinki”.
- **Tool** returned “17 multiplied by 23 is 391.” ADK recorded `multiply(a=17, b=23) -> 391`.
- **Vision** returned “The image contains two shapes: a red circle located in the upper left area and a blue square located in the lower right area.”

## Digital canvas

`src.canvas.Canvas` starts with a white 200 × 200 RGB image. Coordinates start at `(0, 0)` in the upper-left corner and end at `(199, 199)` in the lower-right corner. All operations accept colors in `#RRGGBB` format. Invalid arguments raise `ValueError` before any pixels change.

| Operation | Effect |
| --- | --- |
| `draw_line(x1, y1, x2, y2, color, width=1)` | Draws a line with a width from 1 to 200 pixels. |
| `draw_rectangle(x1, y1, x2, y2, color)` | Fills a rectangle within the bounding box. |
| `draw_ellipse(x1, y1, x2, y2, color)` | Fills an ellipse within the bounding box. |
| `draw_polygon(points, color)` | Fills a polygon from a list of at least three `[x, y]` vertices. |
| `fill_background(color)` | Overwrites all pixels. Typically used to initialize a scene. |

A geometric operation can paint many pixels per call, reducing tool calls and argument size compared with setting pixels one at a time. Each canvas owns one image throughout its lifetime. Across Painter–Critic rounds, that persistence lets the Painter revise the same artwork after receiving feedback. Use `save_png(path)` for a file snapshot or `to_png_bytes()` for an in-memory PNG.

Run the deterministic demonstration and the offline tests from the project root:

```sh
python -m scripts.demo_canvas
python -m pytest
```

The demonstration saves `outputs/canvas_demo/demo.png`. Both commands work offline without API credentials.

## Standalone Painter

The Painter is an ADK `LlmAgent` that interprets a subject and chooses geometric operations to draw it. Its instructions cover the canvas coordinate system, efficient layering from background to foreground, and a final summary based on the drawing operations it performed.

`Canvas` owns the pixels and validates input. `create_drawing_tools(canvas)` binds nine typed Python functions to that instance, and ADK registers them as function tools. The polygon schema exposes a nested array of integers for `[x, y]` pairs. Each operation returns structured feedback, either `{"success": true}` or `{"success": false, "error": "..."}`, so the Painter can correct invalid arguments and retry. A failed validation leaves the canvas unchanged.

From the project root, with the virtual environment activated, a configured Lehmus key, and university network or VPN access, run:

```sh
python -m scripts.demo_painter
python -m scripts.demo_painter --subject "Draw a sailboat at sunset." --output outputs/painter_demo/sailboat.png
python -m pytest -q
```

The demo starts with a fresh canvas and prompts the Painter to draw a house by default. ADK manages all drawing calls. The demo prints the final answer and tool outcomes, then saves a non-blank drawing to `outputs/painter_demo/painter.png` by default. ADK allows at most 24 model calls per invocation. Exceeding the limit exits with an error and does not save a completed drawing.

Offline tests verify the tool schemas and exercise a mocked ADK exchange that draws a polygon, changes actual pixels, and sends the structured result back to the model. The live house demo also completed and saved a valid 200 × 200 RGB PNG. The standalone demo runs only the Painter.

## Multimodal canvas access

The Painter uses the rendered canvas to locate objects, inspect the result of drawing operations, and make targeted edits to existing artwork. The drawing tools and the vision callback share the same `Canvas` instance.

ADK invokes `LlmAgent.before_model_callback` with `CallbackContext` and `LlmRequest` before each model call. The callback in `src/vision.py` exports the current PNG and appends a labeled `google.genai.types.Content` message with role `user` and a `Part.from_bytes(..., mime_type="image/png")` attachment. Returning `None` lets ADK continue the model call. LiteLLM receives the attachment as an OpenAI-compatible `image_url` content block with a PNG data URI. The snapshot follows the complete assistant-call and tool-response sequence.

The callback assigns a new request-local content list. Existing messages and parts stay intact, and session events do not store the snapshot. If the callback runs twice on one request, it replaces its own snapshot and leaves other attachments intact. The standalone Critic uses the same callback factory with a supplied canvas.

With local Lehmus credentials and the university network or VPN, run:

```sh
python -m scripts.demo_painter_vision
python -m scripts.demo_painter --output outputs/painter_vision/house.png
python -m pytest -q
```

The vision script saves `before.png` and `after.png` in `outputs/painter_vision/`. Recognition and editing use separate sessions with identical initial pixels. The model receives the canvas image and the requested action, and the script verifies the edit by comparing pixels from the original blue square, red circle, and white background. Both live commands use the 24-model-call limit. The Step 4 house remains in `outputs/painter_demo/painter.png`.

The offline suite verifies the initial and updated PNG at the LiteLLM transport boundary, checks matching tool call and response IDs, and confirms that session history contains no injected snapshot. Each live turn adds one PNG attachment to the request. This increases the payload relative to text-only requests. The experiments did not benchmark the incremental latency or token cost.

### Live verification

Lehmus accepted both the inline image and the surrounding tool history. In the first recognition run, the Painter correctly identified the red circle in the upper left and blue square in the lower right in 4.2 seconds. It made zero drawing calls, and the canvas bytes were unchanged. The house regression completed with eight successful drawing calls and no failures. The saved 200 × 200 RGB PNG shows the house, red roof, windows, door, grass, and sun.

The first guided edit reached the 24-model-call limit without a final reply. It turned 2,401 of 2,500 blue pixels green, leaving a one-pixel strip on the right and bottom edges. All 2,025 red pixels and 35,475 white pixels were preserved. Exact recoloring from the image alone remains sensitive to the Painter's coordinate estimates.

The repeat run recognized the fixture in 3.1 seconds with zero drawing calls. Its guided edit took 130.6 seconds and again reached the 24-model-call limit without a final reply. ADK executed 53 successful drawing calls, with zero failed or unconfirmed calls. A model call can request multiple tools. The repeat produced the same pixel counts as the first attempt.

## Standalone Critic

The Generator–Critic pattern separates creating artwork from evaluating it. The Painter uses drawing tools to create or refine a canvas. The Critic sees the same kind of inline PNG and compares it with the original subject. It has no drawing tools, so evaluating artwork does not change it. The workflow transfers validated feedback through ADK session state and ends early when the Critic returns `stop`.

The Critic assesses subject adherence, composition and placement, colors and contrast, missing details, and visual coherence. It suggests a small number of geometric edits and explains whether further refinement would be worthwhile. Its 0–10 score is subjective and does not determine the decision.

`CriticFeedback` declares strengths, issues, and suggestions as arrays of nonblank strings, a strict integer score from 0 to 10, a `continue` or `stop` decision, and a nonblank reason. Continue requires at least one suggestion. ADK's `LlmAgent.output_schema` passes the schema to LiteLLM, which sends OpenAI-compatible `response_format.type=json_schema` to Lehmus. All three live runs accepted this format with inline images. The demo validates the returned JSON with Pydantic, including the continue rule, and reports malformed feedback as an error.

```sh
python -m scripts.demo_critic
python -m scripts.demo_painter_vision --output-dir outputs/painter_vision_step6
python -m pytest -q
```

The Critic demo uses a fresh session per canvas and saves input PNGs and validated feedback JSON in `outputs/critic_demo/`. Each live canvas was byte-identical before and after the evaluation. The original Painter PNG and the Critic copy also matched pixel for pixel.

| Canvas | Score | Decision | Time | Feedback |
| --- | ---: | --- | ---: | --- |
| Blank | 0 | Continue | 10.9 s | Correctly identified the blank canvas and proposed geometric steps for all missing elements. |
| Incomplete | 5 | Continue | 9.1 s | Recognized the existing palette and composition. Suggested a centered door, two symmetric windows, and a yellow sun. |
| Painter-generated | 9 | Stop | 6.6 s | Confirmed all required elements and judged a suggested path to be a stylistic addition. |

The offline suite passed 60 tests. It checks native schema and PNG transmission at the LiteLLM boundary, feedback validation and malformed output handling, canvas isolation, and PNG loading.

With revised Painter completion instructions, one guided edit used 5 model responses and 6 successful tool calls in 16.7 seconds, compared with Step 5's 24-call limit exit and 53 successful tool calls in 130.6 seconds. The Step 6 edit produced a final reply and recolored all 2,500 target pixels. It also recolored a 50-pixel white strip immediately above the square, despite the reply claiming the background remained unchanged. The red circle was preserved. The exact-edit check still failed, and these two runs do not establish a general performance trend.

## ADK workflow and Critic-controlled termination

One `Runner.run_async` invocation runs the native `LoopAgent` in a fresh `InMemorySessionService` session. ADK runs Painter, then Critic, on the same persistent canvas. The workflow initializes `subject` once. The Painter's `LlmAgent.output_key` stores its latest text in `painter_summary`, and the Critic's output key stages structured feedback as a validated dictionary.

The Critic's `before_agent_callback` clears the staging slot each turn. The Runner commits the structured output event before ADK invokes `after_agent_callback`. That callback validates the fresh staged feedback and writes it to `critic_feedback`. ADK 2.14.1 emits a lifecycle event for this state change. If the decision is `stop`, the callback sets `CallbackContext.actions.escalate` on that same event. The Runner persists the feedback, and `LoopAgent` exits before starting another Painter. A `continue` decision leaves the loop running, and the Painter receives the latest validated feedback plus the original subject and canvas. The numerical score plays no part in termination.

The production factory defaults to 30 rounds. `LoopAgent.max_iterations` accepts a caller-selected integer from 1 to 30 through the factory. A completed round contains one completed Painter turn and one completed Critic turn. A turn can involve multiple model calls, and one model response can request multiple drawing tool calls. A normal run completes when the Critic chooses `stop` or ADK reaches the configured round limit. The workflow explicitly sets ADK's `RunConfig.max_llm_calls` to `0` by default, which disables call-limit enforcement. Pass a positive `--max-model-calls` value to enable an optional safeguard shared by both agents across the invocation. This safeguard can interrupt a round before the Critic evaluates it. A partial round is a round that started without both agents completing.

| Termination reason | Meaning |
| --- | --- |
| `critic_stop` | ADK received a validated Critic stop event. This takes precedence over reaching the round limit on the same turn. |
| `max_rounds` | ADK completed all allowed rounds and the last Critic decision was continue. |
| `model_call_limit` | The invocation exhausted an explicitly enabled model-call budget. The report retains completed rounds and identifies a partial round. |
| `error` | Structured feedback was invalid or missing, or execution failed for another reason. The report preserves the last completed critique when available. |

The demo defaults to five rounds. To reproduce the live experiments with local Lehmus credentials and network access, run:

```sh
python -m scripts.demo_workflow --max-rounds 5 --output outputs/termination_demo/winter.png
python -m scripts.demo_workflow --max-rounds 5 --subject 'Draw a small house with a red roof, two windows and a door, surrounded by green grass under a blue sky with a yellow sun.' --output outputs/termination_demo/house.png
python -m pytest -q
```

The demo prints execution order, completed rounds, summaries, structured critiques, termination reason, tool outcomes, and duration. It saves the canvas and may save a first-round diagnostic image in a separate `diagnostics/` subdirectory. The production entry point now saves every evaluated round and records the observable conversation.

Mocked ADK runs cover tool-heavy rounds beyond the former default model-call budget, first-round approval, approval after refinement, a stop on the final round, continued refinement at both a 3-round and 30-round cap, independence from score, invalid or missing feedback, opt-in model-call budget exhaustion, and independent workflow state. ADK 2.14.1 emits a `LoopAgent` deprecation warning in favor of Workflow. The pinned release supports the verified lifecycle and escalation behavior.

### Live termination verification

The house run completed Painter → Critic and ended with `critic_stop` after 26.8 seconds. The Critic scored it 10/10 and approved the requested subject. ADK started no second Painter turn. All eight drawing operations succeeded. The saved image shows the requested house, red roof, two windows, door, grass, blue sky, and sun.


The winter run completed five Painter → Critic pairs and ended with `max_rounds` in 458.3 seconds. Its Critic scores were 4, 5, 3, 6, and 4 out of 10, all with `continue`. ADK observed 134 drawing calls, 115 successful and 19 failed. Neither live run had a partial round, model-call budget exit, or endpoint error. Painter 2 received the first Critic feedback and the exact existing image. The final winter PNG differs from the first-round image by 15,937 pixels. The cabin, windows, and tree silhouettes are clearer, while the large green shapes still read as terrain and the snow shadows are detached from their objects. The winter scene did not earn Critic approval.

### Earlier two-round workflow verification

The Lehmus cabin run completed Painter → Critic → Painter → Critic in 138.7 seconds. ADK observed 35 drawing calls, with 32 successes and three failures. Calls comprised 18 polygons, 12 rectangles, three ellipses, and two background fills. The run stayed within the invocation-wide model-call limit.

Painter 2's outgoing request contained Critic 1's validated feedback and a PNG byte-identical to the image Critic 1 evaluated. Comparing the saved diagnostic and final PNGs showed 14,880 changed pixels. The second image has two distinct yellow windows, more recognizable stepped pine silhouettes, and a rounded aurora outline. The aurora is still a solid green mass, and snow still obscures the cabin base. The Critic scored the images 5/10 and 6/10 and chose `continue` both times. The demo completed at its fixed iteration limit.

## Advanced drawing and focused refinement

The original line, rectangle, ellipse, and polygon tools accept an optional opacity from 0 to 1. Their default remains fully opaque. `fill_background` still overwrites the full canvas. Coordinates remain zero-based integers from 0 through 199, and colors use `#RRGGBB`.

| Tool | Parameters and behavior |
| --- | --- |
| `draw_gradient` | Inclusive bounds `x1, y1, x2, y2`, `start_color`, `end_color`, `direction="vertical"`, and `opacity=1.0`. Use `horizontal` for left to right. The first pixel of a one-pixel gradient uses the start color. |
| `draw_bezier_curve` | Four `points` as `[x, y]` pairs in start, first handle, second handle, end order, `color`, `width=1`, and `opacity=1.0`. The curve is sampled along its control polygon and drawn as a connected stroke. |
| `draw_glow` | Center `x, y`, `radius` from 1 to 200, `color`, and `opacity=1.0`. Opacity is strongest at the center and falls smoothly to zero at the radius. |
| `draw_points` | One to 100 explicit `points`, `color`, `radius=1` from 1 to 20, and `opacity=1.0`. Overlapping dots in one call share a single coverage mask. |

All operations validate their parameters before changing pixels. Glow and dot coverage clips at the edges while their centers must lie inside the canvas. Alpha blending keeps the canvas RGB. ADK schema tests and a mocked Painter exchange verify that all four new tools can execute in one model turn and that LiteLLM receives the updated PNG on the next request.

The Painter makes a concise composition plan in its regular turn. It considers the focal point, proportions, palette, lighting, and layering, then establishes the scene before detailing. During refinement it uses the current image and latest Critic feedback to target one or two improvements while preserving successful areas. The Critic now considers visual coherence, depth, proportions, light, and artifacts, and prioritizes feasible local edits.

With the virtual environment active and Lehmus configured for the live commands:

```sh
python -m scripts.demo_advanced_canvas
python -m pytest -q
python -m scripts.demo_painter --subject 'Draw a peaceful night sky with a smooth dark-blue-to-purple gradient, a softly glowing moon, scattered stars and flowing green ribbons of light. Render the scene on the canvas using the registered drawing tools.' --output outputs/artistic_quality_demo/night.png
python -m scripts.demo_workflow --max-rounds 5 --round-snapshots --output outputs/artistic_quality_demo/winter/final.png
```

The sampler saves `outputs/advanced_canvas_demo/primitives.png` and verifies representative pixels. The winter demo's optional diagnostics save one PNG per completed Painter turn and the structured Critic feedback separately from production output. The offline suite passed 105 tests.

The first live night-sky attempt returned proposed code and made zero tool calls. The retry finished in 35.7 seconds with seven successful operations out of ten, including each new tool. Three Bézier requests failed validation for the last control point's x-coordinate before successful retries. The gradient and moon halo are visible and the green ribbons have smooth trajectories. The ribbons have fairly uniform widths and abrupt ends at the canvas edge.

### Visual baseline

The Step 8 house uses readable silhouettes and flat colors. In the first winter round, the bright angular aurora dominates the sky and crowds the cabin roof, and the foreground is mostly white. The five-round winter image separates the cabin and its lit windows more clearly, but the green triangles resemble a second tree line and the blue-grey snow shadows are disconnected. The earlier two-round workflow image rounds the aurora into a solid green mass and still partly buries the cabin in snow. The earlier winter run recorded 19 failures in aggregate. Its retained output does not identify their individual arguments.

### Five-round winter comparison

Both runs used the original subject, Gemma model, 200 × 200 canvas, five-round cap, and 125-model-call budget.

| Run | Critic scores by round | Outcome | Drawing calls | Time |
| --- | --- | --- | --- | --- |
| Previous | 4, 5, 3, 6, 4 | Five rounds, all continue | 134 total, 115 successful, 19 failed | 458.3 s |
| Advanced | 6, 7, 5, 7, 7 | Five rounds, all continue | 118 total, 115 successful, 3 failed | 441.9 s |

The advanced workflow called Bézier 19 times, ellipse 2, glow 6, gradient 2, line 51, grouped points 7, polygon 24, rectangle 6, and background fill once. Two Bézier calls and one polygon call failed on an out-of-range x-coordinate. The second Painter received the exact first-round canvas and feedback. The diagnostic PNGs show a strong initial cabin, layered aurora and snow drifts in round two, growing wall detail in rounds three and four, and heavy tree occlusion by round five. The sky and lighting improved compared with the earlier flat green triangles and detached snow shadows. The earlier image gives a clearer view of the cabin. The new image remains limited by flat foliage, broad aurora bands, and clutter around the focal point. Some Critic suggestions exceeded the raster toolset, such as group movement and gradient transparency at only one endpoint.

Run `python -m scripts.demo_critic --compare-winter` for independent evaluations under the same current Critic configuration. It scored both saved canvases 6/10 and chose continue for each. The two evaluations left the source images unchanged and saved their feedback under `outputs/artistic_quality_demo/winter/comparison/`. Per-round scores across configurations are subjective and the paired experiment does not establish a general quality or runtime improvement.

## Interactive terminal and production runs

Run `.venv/bin/python main.py` from the project root. At **What would you like me to draw?**, enter a natural-language request. The app creates a fresh canvas, ADK session, and run directory for each request. It displays Painter and Critic turn progress, then the evaluated canvas and the Critic's score, decision, and suggestions. After the run it displays the last evaluated image and returns to the prompt. Use `exit`, `quit`, or EOF to leave. Ctrl-C interrupts an active drawing, preserves available artifacts, and exits with status 130.

For a single request:

```sh
.venv/bin/python main.py --subject "Draw a sailing boat during sunset with reflections on the water" --max-rounds 3
```

| Option | Behavior |
| --- | --- |
| `--subject` | Run one nonempty drawing request and exit. Omitting it opens the prompt. |
| `--max-rounds` | Integer upper bound from 1 to 30. Defaults to 30. The Critic can end the run earlier. |
| `--max-model-calls` | Optional positive invocation-wide limit. Disabled by default. |
| `--output-dir` | Directory in which to create unique run subdirectories. Defaults to `outputs/runs/`. |
| `--terminal-width` | Maximum image width in terminal columns. Defaults to 60. |
| `--no-terminal-image` | Show saved image paths in place of ANSI artwork. |

The renderer scales a Pillow copy to fit the terminal width and uses Unicode upper half-blocks with ANSI true-color foreground and background colors. Each cell represents two vertical pixels, with safe handling for a single pixel on the last row. Saved PNGs keep their original 200 × 200 RGB pixels. Compatible UTF-8 true-color terminals can display the image directly, including VS Code's integrated terminal and macOS terminals that advertise color support. Redirected output, `NO_COLOR`, and unsupported terminals show image paths. You can try the renderer offline without a key:

```sh
.venv/bin/python -m scripts.demo_terminal_renderer outputs/termination_demo/house.png
```

### Artifacts and transcript

Each request gets a timestamped directory with a sanitized subject prefix and random suffix. Earlier runs and experimental outputs are preserved.

```text
outputs/runs/<unique-run-id>/
  round_001.png
  round_002.png
  ...
  final.png
  partial.png
  conversation.jsonl
  conversation.md
  run_summary.json
```

Production uses one existing ADK `Runner.run_async` invocation per request. A Painter `after_agent_callback` marks the completed turn. Intermediate text can update `output_key` during tool execution, so it remains in the transcript as a message. The Critic's before-model callback captures the exact inline canvas PNG. The validated feedback event saves that PNG once for the completed round, including an escalated stop round. `final.png` is the latest evaluated round even when a later turn fails. `partial.png` is written only when a round started and did not complete. A run with no evaluated round has no `final.png`.

The app records the exact submitted text before starting ADK and appends JSONL records for observable events as they arrive. Records include agent identity, round, turn boundaries, visible messages, tool arguments and responses, Critic feedback, image references, and the termination outcome. Entries for unanswered calls identify them as unconfirmed. Image bytes, model thought parts, credentials, and authorization headers are excluded. The transcript can be regenerated with `src.conversation_logger.render_markdown(source, destination)`. The run summary records a disabled model-call limit as `null`. It also contains round and tool totals, scores and decisions, the model and canvas information, duration, termination, errors, and relative artifact paths. Failed batch runs return a nonzero exit status.

The offline suite covers actual mocked ADK tool events, pixel-exact evaluated round artifacts, early stops, partial runs, interrupted runs, artifact failure handling, multiple interactive requests, and ANSI layout.

### Live production verification

The sailing-boat request completed three Painter–Critic rounds in 222.6 seconds with a 75-model-call budget. The Critic scored the rounds 6, 7, and 8 out of 10 and chose continue each time. The run terminated at `max_rounds`, with 46 drawing calls, 45 successful, one failed, and zero unconfirmed. There was no partial round or endpoint error. The final canvas shows a sailboat in front of a glowing sunset and layered reflections on the water. The Critic still suggested softer blending at the horizon and stronger rim lighting on the hull.

The production run was exercised through an explicit UTF-8 pseudo-terminal. At 24 columns it emitted 48 ANSI color rows and 1,152 half-blocks across three round previews and the final preview. Redirected output also produced readable paths. The verified run directory is `outputs/runs/20261209_144810_draw-a-sailing-boat-during-sunset-with-r_sgl49aqe/`. Its three round PNGs are full-resolution, `final.png` is byte-identical to the third, and both transcripts were checked for credentials and image payloads. The Markdown transcript regenerated byte-for-byte from JSONL.

### Lehmus connectivity and failed runs

Use a valid Lehmus API key and connect through the university network or VPN. The CLI reports DNS resolution, connection failures, timeouts, authentication or access denial, rate limiting, and HTTP server errors separately. If a timeout or connection problem persists, check the VPN and endpoint before starting a new run.

These optional settings accept values from the process environment or `.env`. Process variables take precedence.

| Setting | Default | Scope |
| --- | ---: | --- |
| `LEHMUS_CONNECT_TIMEOUT` | 15 s | Connection establishment per HTTP attempt |
| `LEHMUS_READ_TIMEOUT` | 120 s | Read inactivity per HTTP attempt |
| `LEHMUS_WRITE_TIMEOUT` | 30 s | Write inactivity per HTTP attempt |
| `LEHMUS_POOL_TIMEOUT` | 15 s | Waiting for a pooled connection |
| `LEHMUS_MAX_HTTP_RETRIES` | 2 | Additional SDK attempts after the first. Set to 0 to disable retries. |
| `LEHMUS_REQUEST_DEADLINE` | 360 s | Total time awaiting one non-streaming completion, including retries and backoff |

Configure time values as positive finite seconds and retries as a nonnegative integer. The SDK retries transient transport failures, rate limits, and qualifying server errors subject to its retry policy and server headers. Backoff and retries share the request deadline, so the deadline can expire before all retries run. The defaults were verified at the SDK transport boundary in offline tests. Slow live Lehmus response times were not measured for this change.

When retries are exhausted or the deadline expires, the invocation ends as `error`. Earlier evaluated round PNGs and `final.png` remain in the run directory. The current canvas is saved separately as `partial.png` when a round started and did not finish. The CLI finalizes the conversation logs and summary when filesystem access permits. Retrying an HTTP completion does not replay a local drawing tool that already executed. External cancellation still follows the interrupted-run path.

The deadline applies to each completion. The workflow retains its existing 30-round maximum and optional model-call budget. A failed run cannot resume from its saved artifacts. Submit a new request after connectivity is restored.
