# Agentic Painter

Agentic Painter is a university coursework project using Google's Agent Development Kit (ADK). The current implementation includes runtime configuration, a startup command, an ADK model factory, capability smoke tests, a persistent digital canvas, and a standalone Painter agent with visual canvas access.

## Planned architecture

The standalone Painter uses drawing tools to modify a 200 × 200 pixel canvas. The Critic will inspect the rendered image and give actionable feedback. ADK will coordinate the two agents until the Critic decides to stop or the system reaches 30 rounds. Both agents will use Gemma 4 31B through the University of Oulu's OpenAI-compatible Lehmus AI endpoint.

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

The startup command validates local settings. The offline unit tests use simulated credentials and mock the LiteLLM transport, so they run without university network access.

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

A geometric operation can paint many pixels per call, reducing tool calls and argument size compared with setting pixels one at a time. Each canvas owns one image throughout its lifetime. In future Painter–Critic rounds, that persistence will let the Painter revise the same artwork after receiving feedback. Use `save_png(path)` for a file snapshot or `to_png_bytes()` for an in-memory PNG.

Run the deterministic demonstration and the offline tests from the project root:

```sh
python -m scripts.demo_canvas
python -m pytest
```

The demonstration saves `outputs/canvas_demo/demo.png`. Both commands work offline without API credentials.

## Standalone Painter

The Painter is an ADK `LlmAgent` that interprets a subject and chooses geometric operations to draw it. Its instructions cover the canvas coordinate system, efficient layering from background to foreground, and a final summary based on the drawing operations it performed.

`Canvas` owns the pixels and validates input. `create_drawing_tools(canvas)` binds five typed Python functions to that instance, and ADK registers them as function tools. The polygon schema exposes a nested array of integers for `[x, y]` pairs. Each operation returns structured feedback, either `{"success": true}` or `{"success": false, "error": "..."}`, so the Painter can correct invalid arguments and retry. A failed validation leaves the canvas unchanged.

From the project root, with the virtual environment activated, a configured Lehmus key, and university network or VPN access, run:

```sh
python -m scripts.demo_painter
python -m scripts.demo_painter --subject "Draw a sailboat at sunset." --output outputs/painter_demo/sailboat.png
python -m pytest -q
```

The demo starts with a fresh canvas and prompts the Painter to draw a house by default. ADK manages all drawing calls. The demo prints the final answer and tool outcomes, then saves a non-blank drawing to `outputs/painter_demo/painter.png` by default. ADK allows at most 24 model calls per invocation. Exceeding the limit exits with an error and does not save a completed drawing.

Offline tests verify the five tool schemas and exercise a mocked ADK exchange that draws a polygon, changes actual pixels, and sends the structured result back to the model. The live house demo also completed and saved a valid 200 × 200 RGB PNG. The Critic and multi-agent workflow remain planned.

## Multimodal canvas access

The Painter uses the rendered canvas to locate objects, inspect the result of drawing operations, and make targeted edits to existing artwork. The drawing tools and the vision callback share the same `Canvas` instance.

ADK invokes `LlmAgent.before_model_callback` with `CallbackContext` and `LlmRequest` before each model call. The callback in `src/vision.py` exports the current PNG and appends a labeled `google.genai.types.Content` message with role `user` and a `Part.from_bytes(..., mime_type="image/png")` attachment. Returning `None` lets ADK continue the model call. LiteLLM receives the attachment as an OpenAI-compatible `image_url` content block with a PNG data URI. The snapshot follows the complete assistant-call and tool-response sequence.

The callback assigns a new request-local content list. Existing messages and parts stay intact, and session events do not store the snapshot. If the callback runs twice on one request, it replaces its own snapshot and leaves other attachments intact. A future Critic can use the same callback factory with a supplied canvas.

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
