"""Incrementally record observable ADK conversation events and render Markdown."""

import json
import math
import re
from collections import Counter, defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from google.adk.events import Event

from .workflow import CRITIC_FEEDBACK, PAINTER_COMPLETED, TURN_STARTED

_CREDENTIAL_LINE = re.compile(
    r"(?i)\b(?:authorization|api[-_ ]?key|access[-_ ]?token|secret)\s*[:=]|\bbearer\s+[\w.-]+"
)
_SENSITIVE_KEYS = {
    "authorization", "proxy_authorization", "api_key", "apikey", "access_token",
    "secret", "headers", "api_base", "inline_data", "image_url", "file_data",
}
_PAYLOAD = re.compile(r"data:[^\s,]+;base64,[A-Za-z0-9+/=_-]+|[A-Za-z0-9+/=_-]{256,}", re.I)
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def redact_text(value: str, secrets: tuple[str, ...]) -> str:
    """Remove configured credentials, authorization lines, and inline payloads."""
    for secret in secrets:
        if secret:
            value = value.replace(secret, "[redacted]")
    value = "\n".join(
        "[redacted]" if _CREDENTIAL_LINE.search(line) else line
        for line in value.split("\n")
    )
    return _CONTROL.sub("", _PAYLOAD.sub("[payload omitted]", value))


class ConversationLogger:
    """Write one flushed JSON record per observed event, with a recoverable transcript."""

    def __init__(self, directory: Path, *, secrets: tuple[str, ...] = ()) -> None:
        self.directory = directory
        self.path = directory / "conversation.jsonl"
        self.path.touch(exist_ok=False)
        self.secrets = tuple(secret for secret in secrets if secret)
        self.seen: set[str] = set()
        self.round = 0
        self.tool_counts: Counter[str] = Counter()
        self.outcomes: Counter[str] = Counter()
        self.pending: dict[tuple, deque[dict]] = defaultdict(deque)

    def safe(self, value: Any) -> Any:
        if isinstance(value, str):
            return redact_text(value, self.secrets)
        if isinstance(value, dict):
            return {
                self.safe(str(key)): (
                    "[redacted]" if str(key).lower().replace("-", "_") in _SENSITIVE_KEYS
                    else self.safe(item)
                )
                for key, item in value.items()
            }
        if isinstance(value, (tuple, list)):
            return [self.safe(item) for item in value]
        if isinstance(value, float) and not math.isfinite(value):
            return str(value)
        if value is None or isinstance(value, (bool, int, float)):
            return value
        return "[non-JSON value omitted]"

    def write(self, kind: str, **fields: Any) -> None:
        record = {"kind": kind, "recorded_at": datetime.now(timezone.utc).isoformat(), **fields}
        with self.path.open("a", encoding="utf-8") as output:
            output.write(json.dumps(self.safe(record), ensure_ascii=False) + "\n")

    def record_event(self, event: Event, *, image: str | None = None) -> None:
        if event.id in self.seen or event.partial:
            return
        self.seen.add(event.id)
        delta = event.actions.state_delta
        started = TURN_STARTED in delta
        if started and event.author == "Painter":
            self.round += 1
        completed = PAINTER_COMPLETED in delta or CRITIC_FEEDBACK in delta
        messages = [
            part.text for part in (event.content.parts or []) if part.text and not part.thought
        ] if event.content else []
        calls = []
        for call in event.get_function_calls():
            entry = {"id": call.id, "name": call.name, "arguments": call.args}
            calls.append(entry)
            self.tool_counts[self.safe(call.name) or "unknown"] += 1
            self.pending[(event.author, call.name, call.id)].append(
                {"author": event.author, "round": self.round, "call_id": call.id, "tool": call.name}
            )
        responses = []
        for response in event.get_function_responses():
            payload = response.response or {}
            key = (event.author, response.name, response.id)
            outcome = "unmatched"
            if response.id and self.pending.get(key):
                self.pending[key].popleft()
                flag = payload.get("success")
                outcome = "successful" if flag is True else "failed" if flag is False else "unconfirmed"
                self.outcomes[outcome] += 1
            responses.append({
                "id": response.id, "name": response.name, "response": payload, "outcome": outcome
            })
        if any((started, completed, messages, calls, responses, event.error_code)):
            self.write(
                "adk_event", event_id=event.id, event_time=event.timestamp, round=self.round or None,
                author=event.author, turn_started=started, turn_completed=completed,
                messages=messages, tool_calls=calls, tool_responses=responses,
                critic_feedback=delta.get(CRITIC_FEEDBACK), image=image,
                error_code=event.error_code, escalated=bool(event.actions.escalate),
            )

    def finish_calls(self) -> None:
        for entries in self.pending.values():
            while entries:
                self.write("unconfirmed_tool_call", **entries.popleft())
                self.outcomes["unconfirmed"] += 1

    def write_markdown(self) -> None:
        render_markdown(self.path, self.directory / "conversation.md")


def render_markdown(source: Path, destination: Path) -> None:
    """Rebuild the human-readable transcript from the structured log alone."""
    with source.open(encoding="utf-8") as records, destination.open("w", encoding="utf-8") as output:
        output.write("# Drawing conversation\n")
        for line in records:
            entry = json.loads(line)
            actor = entry.get("author", entry["kind"])
            round_number = entry.get("round")
            heading = f"Round {round_number} · {actor}" if round_number else actor
            output.write(f"\n## {heading}\n\n")
            for message in entry.pop("messages", []):
                display_text = "\n".join(line.rstrip() for line in message.split("\n"))
                output.write(f"{display_text}\n\n")
            details = {key: value for key, value in entry.items() if value or value == 0}
            if details:
                body = json.dumps(details, indent=2, ensure_ascii=False)
                fence = "~" * max(3, 1 + max(map(len, re.findall(r"~+", body)), default=0))
                output.write(f"{fence}json\n{body}\n{fence}\n")
