# Agentic Painter

Agentic Painter is a university coursework project using Google's Agent Development Kit (ADK). The current implementation includes runtime configuration, a startup command, an ADK model factory, and capability smoke tests.

## Planned architecture

The Painter will use drawing tools to modify a 200 × 200 pixel canvas. The Critic will inspect the rendered image and give actionable feedback. ADK will coordinate the two agents until the Critic decides to stop or the system reaches 30 rounds. Both agents will use Gemma 4 31B through the University of Oulu's OpenAI-compatible Lehmus AI endpoint.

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

The offline suite verifies the factory settings, a mocked two-turn tool exchange through ADK, and exact PNG byte forwarding to LiteLLM. Live text generation, tool calling, and vision are unverified because no Lehmus credential was available in the development workspace.
