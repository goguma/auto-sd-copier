from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
import json
from pathlib import Path
import secrets


@dataclass(slots=True)
class SessionRecord:
    session_id: str
    started_at: str
    completed_at: str | None
    source_label: str | None
    manufacturer: str
    files_total: int
    bytes_total: int
    copied: int = 0
    skipped: int = 0
    conflicts: int = 0
    status: str = "running"
    error: str | None = None


class SessionStore:
    def __init__(self, directory: Path, mirror_directory: Path | None = None) -> None:
        self.directory = directory
        self.mirror_directory = mirror_directory

    def start(
        self,
        *,
        source_label: str | None,
        manufacturer: str,
        files_total: int,
        bytes_total: int,
    ) -> SessionRecord:
        now = datetime.now().astimezone()
        record = SessionRecord(
            session_id=f"{now:%Y%m%d-%H%M%S}-{secrets.token_hex(3)}",
            started_at=now.isoformat(),
            completed_at=None,
            source_label=source_label,
            manufacturer=manufacturer,
            files_total=files_total,
            bytes_total=bytes_total,
        )
        self.save(record)
        self._write_incomplete_marker(record)
        return record

    def save(self, record: SessionRecord) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory / f"{record.session_id}.json"
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps(asdict(record), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        temporary.replace(path)
        if self.mirror_directory is not None:
            try:
                self.mirror_directory.mkdir(parents=True, exist_ok=True)
                mirror = self.mirror_directory / path.name
                mirror_temporary = mirror.with_suffix(".json.tmp")
                mirror_temporary.write_text(
                    json.dumps(asdict(record), ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
                mirror_temporary.replace(mirror)
            except OSError:
                # Local state remains authoritative if NAS disappears.
                pass

    def finish(
        self,
        record: SessionRecord,
        *,
        status: str,
        copied: int = 0,
        skipped: int = 0,
        conflicts: int = 0,
        error: str | None = None,
    ) -> None:
        record.completed_at = datetime.now().astimezone().isoformat()
        record.status = status
        record.copied = copied
        record.skipped = skipped
        record.conflicts = conflicts
        record.error = error
        self.save(record)
        self._remove_incomplete_marker(record)

    def _write_incomplete_marker(self, record: SessionRecord) -> None:
        if self.mirror_directory is None:
            return
        try:
            self.mirror_directory.mkdir(parents=True, exist_ok=True)
            (self.mirror_directory / f"{record.session_id}.incomplete").write_text(
                record.started_at + "\n", encoding="utf-8"
            )
        except OSError:
            pass

    def _remove_incomplete_marker(self, record: SessionRecord) -> None:
        if self.mirror_directory is None:
            return
        try:
            (self.mirror_directory / f"{record.session_id}.incomplete").unlink(
                missing_ok=True
            )
        except OSError:
            pass

    def recover_interrupted(self) -> int:
        if not self.directory.exists():
            return 0
        recovered = 0
        for path in self.directory.glob("*.json"):
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                if raw.get("status") != "running":
                    continue
                raw["status"] = "interrupted"
                raw["completed_at"] = datetime.now().astimezone().isoformat()
                raw["error"] = "Application stopped before backup completed"
                temporary = path.with_suffix(".json.tmp")
                temporary.write_text(
                    json.dumps(raw, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
                temporary.replace(path)
                recovered += 1
            except (OSError, ValueError):
                continue
        return recovered


def cleanup_partial_files(destination: Path) -> int:
    if not destination.is_dir():
        return 0
    cleaned = 0
    for path in destination.rglob(".*.part-*"):
        try:
            path.unlink()
            cleaned += 1
        except OSError:
            continue
    return cleaned
