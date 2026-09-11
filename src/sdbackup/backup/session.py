from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
import hashlib
import json
from pathlib import Path
import secrets
from typing import Iterable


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
    source_fingerprint: str | None = None
    files_done: int = 0
    bytes_done: int = 0
    current_file: str | None = None
    last_progress_at: str | None = None
    resume_count: int = 0


def source_fingerprint(source_root: Path, paths: Iterable[Path]) -> str:
    """Return a stable identity for the media-file snapshot on a card."""
    digest = hashlib.sha256()
    entries: list[tuple[str, int]] = []
    for path in paths:
        relative = path.relative_to(source_root).as_posix()
        entries.append((relative, path.stat().st_size))
    for relative, size in sorted(entries):
        digest.update(relative.encode("utf-8", errors="surrogateescape"))
        digest.update(b"\0")
        digest.update(str(size).encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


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
        source_fingerprint: str | None = None,
        mirror: bool = True,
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
            source_fingerprint=source_fingerprint,
        )
        self.save(record, mirror=mirror)
        if mirror:
            self._write_incomplete_marker(record)
        return record

    def save(self, record: SessionRecord, *, mirror: bool = True) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory / f"{record.session_id}.json"
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps(asdict(record), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        temporary.replace(path)
        if mirror and self.mirror_directory is not None:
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

    def resume(self, record: SessionRecord, *, mirror: bool = False) -> None:
        record.status = "running"
        record.completed_at = None
        record.error = None
        record.resume_count += 1
        self.save(record, mirror=mirror)
        if mirror:
            self._write_incomplete_marker(record)

    def checkpoint(
        self,
        record: SessionRecord,
        *,
        files_done: int,
        bytes_done: int,
        current_file: str | None,
    ) -> None:
        record.files_done = files_done
        record.bytes_done = bytes_done
        record.current_file = current_file
        record.last_progress_at = datetime.now().astimezone().isoformat()
        # Checkpoints must never block the UI on a hard-mounted NAS.
        self.save(record, mirror=False)

    def find_resumable(self, fingerprint: str) -> SessionRecord | None:
        if not self.directory.exists():
            return None
        matches: list[SessionRecord] = []
        for path in self.directory.glob("*.json"):
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                if raw.get("status") not in {"running", "interrupted"}:
                    continue
                if raw.get("source_fingerprint") != fingerprint:
                    continue
                matches.append(SessionRecord(**raw))
            except (OSError, TypeError, ValueError):
                continue
        return max(matches, key=lambda item: item.started_at, default=None)

    def sync_mirror(self, record: SessionRecord) -> None:
        """Mirror local state from a worker that is allowed to wait for NFS."""
        self.save(record, mirror=True)
        if record.status == "running":
            self._write_incomplete_marker(record)
        else:
            self._remove_incomplete_marker(record)

    def finish(
        self,
        record: SessionRecord,
        *,
        status: str,
        copied: int = 0,
        skipped: int = 0,
        conflicts: int = 0,
        error: str | None = None,
        mirror: bool = True,
    ) -> None:
        record.completed_at = datetime.now().astimezone().isoformat()
        record.status = status
        record.copied = copied
        record.skipped = skipped
        record.conflicts = conflicts
        record.error = error
        record.files_done = record.files_total if status == "complete" else record.files_done
        record.bytes_done = record.bytes_total if status == "complete" else record.bytes_done
        record.current_file = None
        self.save(record, mirror=mirror)
        if mirror:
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
