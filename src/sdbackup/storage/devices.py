from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import subprocess
from typing import Any, Callable


SUPPORTED_FILESYSTEMS = frozenset({"vfat", "exfat", "ntfs", "ext4"})


@dataclass(frozen=True, slots=True)
class SourcePartition:
    device: Path
    filesystem: str
    label: str | None
    uuid: str | None
    size_bytes: int
    mount_points: tuple[Path, ...]


def _mounted_paths(raw: list[str | None] | None) -> tuple[Path, ...]:
    return tuple(Path(item) for item in (raw or []) if item and not item.startswith("["))


def parse_lsblk(payload: str) -> tuple[SourcePartition, ...]:
    data = json.loads(payload)
    partitions: list[SourcePartition] = []
    for disk in data.get("blockdevices", []):
        # The appliance boots from MMC. Only a USB reader is a backup source.
        if disk.get("type") != "disk" or disk.get("tran") != "usb":
            continue
        for child in disk.get("children") or []:
            filesystem = str(child.get("fstype") or "").lower()
            mounts = _mounted_paths(child.get("mountpoints"))
            if child.get("type") != "part" or filesystem not in SUPPORTED_FILESYSTEMS:
                continue
            if any(path in (Path("/"), Path("/boot"), Path("/boot/firmware")) for path in mounts):
                continue
            partitions.append(
                SourcePartition(
                    device=Path(child["path"]),
                    filesystem=filesystem,
                    label=child.get("label"),
                    uuid=child.get("uuid"),
                    size_bytes=int(child.get("size") or 0),
                    mount_points=mounts,
                )
            )
    return tuple(partitions)


def run_lsblk() -> str:
    result = subprocess.run(
        [
            "lsblk", "-bJ",
            "-o", "NAME,PATH,TYPE,TRAN,FSTYPE,SIZE,LABEL,UUID,MOUNTPOINTS",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout


class SourceDetector:
    def __init__(self, reader: Callable[[], str] = run_lsblk) -> None:
        self.reader = reader

    def detect(self) -> tuple[SourcePartition, ...]:
        return parse_lsblk(self.reader())
