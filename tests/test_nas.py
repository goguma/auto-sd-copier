from pathlib import Path
import unittest

from sdbackup.config import DestinationConfig
from sdbackup.system.nas import NasHealthChecker, parse_mountinfo


MOUNTINFO = """36 25 0:32 / /mnt/nas rw,relatime - nfs4 192.0.2.10:/export/media rw,vers=4.0
"""


class MountInfoTests(unittest.TestCase):
    def test_parses_nfs_mount(self) -> None:
        mount = parse_mountinfo(MOUNTINFO)[0]
        self.assertEqual(mount.mount_point, Path("/mnt/nas"))
        self.assertEqual(mount.filesystem, "nfs4")
        self.assertEqual(mount.source, "192.0.2.10:/export/media")
        self.assertIn("rw", mount.options)

    def test_accepts_expected_writable_mount(self) -> None:
        config = DestinationConfig(
            path=Path("/mnt/nas/Photo"),
            mount_point=Path("/mnt/nas"),
            expected_source="192.0.2.10:/export/media",
        )
        checker = NasHealthChecker(
            config,
            mountinfo_reader=lambda: MOUNTINFO,
            writable_probe=lambda _: True,
        )
        original_is_dir = Path.is_dir
        try:
            Path.is_dir = lambda self: self == Path("/mnt/nas/Photo")  # type: ignore[method-assign]
            status = checker.check()
        finally:
            Path.is_dir = original_is_dir  # type: ignore[method-assign]
        self.assertTrue(status.ready)

    def test_rejects_wrong_source(self) -> None:
        config = DestinationConfig(expected_source="other:/export")
        checker = NasHealthChecker(config, mountinfo_reader=lambda: MOUNTINFO)
        status = checker.check()
        self.assertFalse(status.ready)
        self.assertIn("Unexpected source", status.message)

    def test_prefers_nfs_over_automount_at_same_path(self) -> None:
        mountinfo = (
            "35 25 0:31 / /mnt/nas rw - autofs systemd-1 rw\n"
            + MOUNTINFO
        )
        config = DestinationConfig(
            path=Path("/mnt/nas/Photo"),
            expected_source="192.0.2.10:/export/media",
        )
        checker = NasHealthChecker(
            config,
            mountinfo_reader=lambda: mountinfo,
            writable_probe=lambda _: True,
        )
        original_is_dir = Path.is_dir
        try:
            Path.is_dir = lambda self: True  # type: ignore[method-assign]
            status = checker.check()
        finally:
            Path.is_dir = original_is_dir  # type: ignore[method-assign]
        self.assertTrue(status.ready)

    def test_write_probe_can_authorize_hardened_read_only_parent_mount(self) -> None:
        mountinfo = MOUNTINFO.replace(" /mnt/nas rw,", " /mnt/nas ro,")
        config = DestinationConfig(
            path=Path("/mnt/nas/Photo"),
            expected_source="192.0.2.10:/export/media",
        )
        checker = NasHealthChecker(
            config,
            mountinfo_reader=lambda: mountinfo,
            writable_probe=lambda _: True,
        )
        original_is_dir = Path.is_dir
        try:
            Path.is_dir = lambda self: True  # type: ignore[method-assign]
            status = checker.check()
        finally:
            Path.is_dir = original_is_dir  # type: ignore[method-assign]
        self.assertTrue(status.ready)


if __name__ == "__main__":
    unittest.main()
