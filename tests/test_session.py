import json
from pathlib import Path
import tempfile
import unittest

from sdbackup.backup.session import SessionStore, cleanup_partial_files


class SessionStoreTests(unittest.TestCase):
    def test_records_completed_session(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = SessionStore(Path(directory))
            record = store.start(
                source_label="K-1",
                manufacturer="Pentax",
                files_total=13,
                bytes_total=100,
            )
            store.finish(record, status="complete", copied=13)
            raw = json.loads((Path(directory) / f"{record.session_id}.json").read_text())
        self.assertEqual(raw["status"], "complete")
        self.assertEqual(raw["copied"], 13)

    def test_marks_running_session_interrupted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = SessionStore(Path(directory))
            record = store.start(
                source_label=None,
                manufacturer="Unknown",
                files_total=1,
                bytes_total=1,
            )
            self.assertEqual(store.recover_interrupted(), 1)
            raw = json.loads((Path(directory) / f"{record.session_id}.json").read_text())
        self.assertEqual(raw["status"], "interrupted")

    def test_cleans_only_partial_files(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            partial = root / ".photo.jpg.part-123"
            completed = root / "photo.jpg"
            partial.write_bytes(b"partial")
            completed.write_bytes(b"complete")
            self.assertEqual(cleanup_partial_files(root), 1)
            self.assertFalse(partial.exists())
            self.assertTrue(completed.exists())

    def test_mirrors_metadata_and_removes_incomplete_marker(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = SessionStore(root / "local", root / "nas")
            record = store.start(
                source_label="K-1",
                manufacturer="Pentax",
                files_total=1,
                bytes_total=10,
            )
            marker = root / "nas" / f"{record.session_id}.incomplete"
            self.assertTrue(marker.exists())
            store.finish(record, status="complete", copied=1)
            self.assertFalse(marker.exists())
            self.assertTrue((root / "nas" / f"{record.session_id}.json").exists())


if __name__ == "__main__":
    unittest.main()
