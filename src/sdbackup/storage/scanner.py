from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class ScanResult:
    files: int
    bytes_total: int
    paths: tuple[Path, ...] = ()


def scan_tree(root: Path) -> ScanResult:
    files = 0
    bytes_total = 0
    paths: list[Path] = []
    for path in root.rglob("*"):
        try:
            if path.is_file() and not path.is_symlink():
                files += 1
                bytes_total += path.stat().st_size
                paths.append(path)
        except OSError:
            continue
    return ScanResult(files, bytes_total, tuple(paths))
