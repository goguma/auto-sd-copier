from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import secrets
from typing import Callable

from sdbackup.config import DestinationConfig


@dataclass(frozen=True, slots=True)
class MountInfo:
    mount_point: Path
    filesystem: str
    source: str
    options: frozenset[str]


@dataclass(frozen=True, slots=True)
class NasStatus:
    ready: bool
    message: str
    mount: MountInfo | None = None


def _unescape_mount_field(value: str) -> str:
    for encoded, decoded in (
        ("\\040", " "),
        ("\\011", "\t"),
        ("\\012", "\n"),
        ("\\134", "\\"),
    ):
        value = value.replace(encoded, decoded)
    return value


def parse_mountinfo(text: str) -> tuple[MountInfo, ...]:
    mounts: list[MountInfo] = []
    for line in text.splitlines():
        if " - " not in line:
            continue
        left, right = line.split(" - ", 1)
        left_fields = left.split()
        right_fields = right.split()
        if len(left_fields) < 6 or len(right_fields) < 2:
            continue
        mounts.append(
            MountInfo(
                mount_point=Path(_unescape_mount_field(left_fields[4])),
                filesystem=right_fields[0],
                source=_unescape_mount_field(right_fields[1]),
                options=frozenset(left_fields[5].split(",")),
            )
        )
    return tuple(mounts)


def read_mountinfo() -> str:
    return Path("/proc/self/mountinfo").read_text(encoding="utf-8")


def probe_writable(directory: Path) -> bool:
    probe = directory / f".sdbackup-probe-{os.getpid()}-{secrets.token_hex(4)}"
    descriptor: int | None = None
    try:
        descriptor = os.open(probe, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.fsync(descriptor)
        return True
    except OSError:
        return False
    finally:
        if descriptor is not None:
            os.close(descriptor)
        try:
            probe.unlink(missing_ok=True)
        except OSError:
            pass


class NasHealthChecker:
    def __init__(
        self,
        config: DestinationConfig,
        *,
        mountinfo_reader: Callable[[], str] = read_mountinfo,
        writable_probe: Callable[[Path], bool] = probe_writable,
    ) -> None:
        self.config = config
        self.mountinfo_reader = mountinfo_reader
        self.writable_probe = writable_probe

    def check(self) -> NasStatus:
        # Accessing the destination triggers x-systemd.automount before mountinfo
        # is inspected. Failure is reported below without ever treating the bare
        # local mount directory as a valid destination.
        destination_available = self.config.path.is_dir()
        mounts = parse_mountinfo(self.mountinfo_reader())
        expected_mount = self.config.mount_point.resolve()
        candidates = tuple(item for item in mounts if item.mount_point == expected_mount)
        mount = next(
            (item for item in candidates if item.filesystem in self.config.allowed_filesystems),
            candidates[-1] if candidates else None,
        )

        if mount is None:
            return NasStatus(False, f"Not mounted: {expected_mount}")
        if mount.filesystem not in self.config.allowed_filesystems:
            return NasStatus(False, f"Unexpected filesystem: {mount.filesystem}", mount)
        if self.config.expected_source and mount.source != self.config.expected_source:
            return NasStatus(False, f"Unexpected source: {mount.source}", mount)
        if not destination_available:
            return NasStatus(False, f"Destination unavailable: {self.config.path}", mount)
        if self.config.write_probe:
            # A hardened systemd unit may expose the parent NFS mount as `ro`
            # while bind-remounting only the configured destination writable.
            # The exclusive create/fsync/unlink probe is the authoritative test.
            if not self.writable_probe(self.config.path):
                return NasStatus(False, "Destination is not writable", mount)
        elif "rw" not in mount.options:
            return NasStatus(False, "NAS is mounted read-only", mount)
        return NasStatus(True, "NAS connected", mount)
