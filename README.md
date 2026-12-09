# Agentic Painter

Agentic Painter is a university coursework project using Google's Agent Development Kit (ADK). This initialization step implements runtime configuration, a startup command, and offline configuration tests.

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

Future calls to Lehmus require access to the university network or VPN. The initialization command checks local settings and prints the canvas size and round limit. The configuration tests use simulated credentials and run offline.

```sh
python main.py
python -m pytest
```
