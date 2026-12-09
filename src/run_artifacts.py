"""Manage full-resolution PNGs and metadata for one production drawing request."""

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from tempfile import mkdtemp


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class RunArtifacts:
    """Own a unique output directory and its sequential evaluated snapshots."""

    def __init__(self, root: Path, safe_subject: str) -> None:
        self.started_at = utc_now()
        slug = re.sub(r"[^a-z0-9]+", "-", safe_subject.lower()).strip("-")[:40] or "drawing"
        prefix = f"{self.started_at:%Y%m%d_%H%M%S}_{slug}_"
        root.mkdir(parents=True, exist_ok=True)
        self.directory = Path(mkdtemp(prefix=prefix, dir=root))
        self.round_images: list[Path] = []
        self.final_image: Path | None = None
        self.partial_image: Path | None = None

    def save_round(self, png: bytes) -> Path:
        path = self.directory / f"round_{len(self.round_images) + 1:03}.png"
        self._write(path, png)
        self.round_images.append(path)
        final_path = self.directory / "final.png"
        self._write(final_path, png)
        self.final_image = final_path
        return path

    def save_partial(self, png: bytes) -> None:
        path = self.directory / "partial.png"
        self._write(path, png)
        self.partial_image = path

    def save_summary(self, summary: dict) -> None:
        self._write(
            self.directory / "run_summary.json",
            (json.dumps(summary, ensure_ascii=False, indent=2) + "\n").encode(),
        )

    @staticmethod
    def _write(path: Path, data: bytes) -> None:
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_bytes(data)
        temporary.replace(path)
