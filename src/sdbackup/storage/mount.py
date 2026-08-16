from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import stat
import subprocess
from typing import Callable, Sequence

from sdbackup.storage.devices import SourcePartition


class SourceMountError(RuntimeError):
    pass


Runner = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]


def run_command(arguments: Sequence[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(arguments),
        check=False,
        capture_output=True,
        text=True,
    )


@dataclass(slots=True)
class SourceMounter:
    mount_point: Path
    runner: Runner = run_command
    require_block_device: bool = True

    def mount_read_only(self, partition: SourcePartition) -> Path:
        if partition.mount_points and self.mount_point not in partition.mount_points:
            locations = ", ".join(map(str, partition.mount_points))
            raise SourceMountError(f"SD is already mounted at {locations}")
        if self.require_block_device:
            try:
                mode = partition.device.stat().st_mode
            except OSError as exc:
                raise SourceMountError(f"Source device unavailable: {partition.device}") from exc
            if not stat.S_ISBLK(mode):
                raise SourceMountError(f"Not a block device: {partition.device}")

        self.mount_point.mkdir(parents=True, exist_ok=True)
        if self.mount_point in partition.mount_points:
            self._verify_read_only()
            return self.mount_point

        result = self.runner(
            (
                "mount",
                "-t", partition.filesystem,
                "-o", "ro,nosuid,nodev,noexec",
                str(partition.device),
                str(self.mount_point),
            )
        )
        if result.returncode != 0:
            detail = result.stderr.strip() or result.stdout.strip() or "mount failed"
            raise SourceMountError(detail)
        self._verify_read_only()
        return self.mount_point

    def _verify_read_only(self) -> None:
        result = self.runner(("findmnt", "-n", "-o", "OPTIONS", "--target", str(self.mount_point)))
        options = frozenset(result.stdout.strip().split(","))
        if result.returncode != 0 or "ro" not in options:
            self.unmount()
            raise SourceMountError("Source mount is not read-only")

    def unmount(self) -> None:
        # Recursive unmount also clears accidentally stacked mounts left by a
        # reader being removed and re-enumerated under a new /dev/sdX name.
        result = self.runner(("umount", "--recursive", str(self.mount_point)))
        if result.returncode not in (0, 32):
            raise SourceMountError(result.stderr.strip() or "unmount failed")
