from pathlib import Path
import subprocess
import tempfile
import unittest

from sdbackup.storage.devices import SourcePartition
from sdbackup.storage.mount import SourceMountError, SourceMounter


def partition(*, mounted: tuple[Path, ...] = ()) -> SourcePartition:
    return SourcePartition(Path("/dev/sda1"), "exfat", "CAM", "abc", 100, mounted)


class FakeRunner:
    def __init__(self, *, options: str = "ro,nosuid,nodev,noexec") -> None:
        self.commands: list[tuple[str, ...]] = []
        self.options = options

    def __call__(self, command: tuple[str, ...]) -> subprocess.CompletedProcess[str]:
        self.commands.append(tuple(command))
        stdout = self.options if command[0] == "findmnt" else ""
        return subprocess.CompletedProcess(command, 0, stdout, "")


class SourceMounterTests(unittest.TestCase):
    def test_mounts_with_read_only_safety_options(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            runner = FakeRunner()
            mounter = SourceMounter(Path(directory) / "source", runner, False)
            mounter.mount_read_only(partition())
        self.assertIn("ro,nosuid,nodev,noexec", runner.commands[0])

    def test_rejects_media_mounted_elsewhere(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            mounter = SourceMounter(Path(directory) / "source", FakeRunner(), False)
            with self.assertRaises(SourceMountError):
                mounter.mount_read_only(partition(mounted=(Path("/media/card"),)))

    def test_rejects_mount_without_ro_option(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            mounter = SourceMounter(Path(directory) / "source", FakeRunner(options="rw"), False)
            with self.assertRaises(SourceMountError):
                mounter.mount_read_only(partition())


if __name__ == "__main__":
    unittest.main()
