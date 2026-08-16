from datetime import datetime
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from sdbackup.backup.engine import BackupEngine
from sdbackup.backup.engine import media_files


class BackupEngineTests(unittest.TestCase):
    def test_filters_appledouble_sidecar(self) -> None:
        paths = (
            Path("/card/DCIM/100PENTX/IMGP1.JPG"),
            Path("/card/DCIM/100PENTX/._IMGP1.JPG"),
        )
        self.assertEqual(media_files(paths), (paths[0],))

    def test_copies_media_and_ignores_system_files(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            destination = root / "Photo"
            source.mkdir()
            destination.mkdir()
            photo = source / "IMGP0001.PEF"
            photo.write_bytes(b"photo-data")
            system = source / ".DS_Store"
            system.write_bytes(b"metadata")
            progress = []
            with patch(
                "sdbackup.backup.engine.capture_datetime",
                return_value=datetime(2026, 8, 12, 12, 0),
            ):
                result = BackupEngine(chunk_size=4, minimum_free_bytes=0).copy(
                    source, (photo, system), destination, "Pentax", progress.append
                )
            target = destination / "Pentax/2026/2026-08-12/IMGP0001.PEF"
            self.assertEqual(target.read_bytes(), b"photo-data")
            self.assertFalse((destination / ".DS_Store").exists())
            self.assertEqual(result.copied, 1)
            self.assertTrue(progress)

    def test_skips_identical_existing_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            destination = root / "Photo"
            source.mkdir()
            target_dir = destination / "Pentax/2026/2026-08-12"
            target_dir.mkdir(parents=True)
            photo = source / "A.PEF"
            photo.write_bytes(b"same")
            (target_dir / "A.PEF").write_bytes(b"same")
            with patch(
                "sdbackup.backup.engine.capture_datetime",
                return_value=datetime(2026, 8, 12),
            ):
                result = BackupEngine(minimum_free_bytes=0).copy(
                    source, (photo,), destination, "Pentax", lambda _: None
                )
            self.assertEqual(result.skipped, 1)
            self.assertEqual(result.copied, 0)


if __name__ == "__main__":
    unittest.main()
