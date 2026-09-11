from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import shutil
from threading import Event
from typing import Callable

from sdbackup.backup.destination import destination_for
from sdbackup.backup.metadata import capture_datetime


MEDIA_EXTENSIONS = frozenset({
    ".jpg", ".jpeg", ".heif", ".heic",
    ".arw", ".dng", ".pef", ".cr2", ".cr3", ".nef", ".nrw",
    ".orf", ".rw2", ".raf", ".srw",
    ".mp4", ".mov", ".mts", ".avi", ".insv",
})


class BackupError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class BackupProgress:
    files_done: int
    files_total: int
    bytes_done: int
    bytes_total: int
    current_file: str


@dataclass(frozen=True, slots=True)
class BackupResult:
    copied: int
    skipped: int
    conflicts: int
    bytes_copied: int


ProgressCallback = Callable[[BackupProgress], None]


def media_files(paths: tuple[Path, ...]) -> tuple[Path, ...]:
    return tuple(
        path
        for path in paths
        if path.suffix.lower() in MEDIA_EXTENSIONS
        and not path.name.startswith((".", "._"))
        and not any(part.startswith(".") for part in path.parts)
    )


def _same_file(source: Path, destination: Path, chunk_size: int) -> bool:
    if source.stat().st_size != destination.stat().st_size:
        return False
    source_hash = hashlib.sha256()
    destination_hash = hashlib.sha256()
    with source.open("rb") as left, destination.open("rb") as right:
        while True:
            left_chunk = left.read(chunk_size)
            right_chunk = right.read(chunk_size)
            if not left_chunk and not right_chunk:
                break
            source_hash.update(left_chunk)
            destination_hash.update(right_chunk)
    return source_hash.digest() == destination_hash.digest()


class BackupEngine:
    def __init__(
        self,
        *,
        chunk_size: int = 8 * 1024 * 1024,
        minimum_free_bytes: int = 1024**3,
        verification: str = "sha256",
    ) -> None:
        if verification not in {"size", "sha256"}:
            raise ValueError(f"Unsupported verification mode: {verification}")
        self.chunk_size = chunk_size
        self.minimum_free_bytes = minimum_free_bytes
        self.verification = verification

    def copy(
        self,
        source_root: Path,
        paths: tuple[Path, ...],
        destination_root: Path,
        manufacturer: str,
        progress: ProgressCallback,
        cancel: Event | None = None,
    ) -> BackupResult:
        candidates = media_files(paths)
        total_bytes = sum(path.stat().st_size for path in candidates)
        usage = shutil.disk_usage(destination_root)
        required = total_bytes + max(self.minimum_free_bytes, int(total_bytes * 0.05))
        if usage.free < required:
            raise BackupError("NAS free space is insufficient")

        copied = skipped = conflicts = bytes_done = 0
        for index, source in enumerate(candidates, start=1):
            if cancel and cancel.is_set():
                raise BackupError("Backup cancelled")
            relative = source.relative_to(source_root).as_posix()
            target = destination_for(
                destination_root,
                manufacturer or "Unknown",
                capture_datetime(source),
                source.name,
            )
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                if _same_file(source, target, self.chunk_size):
                    skipped += 1
                    bytes_done += source.stat().st_size
                    progress(BackupProgress(index, len(candidates), bytes_done, total_bytes, relative))
                    continue
                conflicts += 1
                conflict_root = destination_root / "_Conflicts" / manufacturer
                target = conflict_root / target.parent.name / source.name
                counter = 2
                while target.exists():
                    target = target.with_name(f"{source.stem}__{counter}{source.suffix}")
                    counter += 1
                target.parent.mkdir(parents=True, exist_ok=True)

            temporary = target.with_name(f".{target.name}.part-{os.getpid()}")
            # A previous power loss can leave only this target's hidden part.
            # Remove it lazily instead of walking the entire NAS tree at boot.
            for stale in target.parent.glob(f".{target.name}.part-*"):
                try:
                    stale.unlink()
                except OSError:
                    pass
            try:
                with source.open("rb") as input_stream, temporary.open("xb") as output_stream:
                    while chunk := input_stream.read(self.chunk_size):
                        if cancel and cancel.is_set():
                            raise BackupError("Backup cancelled")
                        output_stream.write(chunk)
                        bytes_done += len(chunk)
                        progress(BackupProgress(index - 1, len(candidates), bytes_done, total_bytes, relative))
                    output_stream.flush()
                    os.fsync(output_stream.fileno())
                if self.verification == "sha256":
                    if not _same_file(source, temporary, self.chunk_size):
                        raise BackupError(f"SHA-256 verification failed: {relative}")
                elif temporary.stat().st_size != source.stat().st_size:
                    raise BackupError(f"Size verification failed: {relative}")
                temporary.replace(target)
                copied += 1
                progress(BackupProgress(index, len(candidates), bytes_done, total_bytes, relative))
            finally:
                temporary.unlink(missing_ok=True)
        return BackupResult(copied, skipped, conflicts, bytes_done)
