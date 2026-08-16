from pathlib import Path
import tempfile
import unittest

from sdbackup.storage.scanner import scan_tree


class ScannerTests(unittest.TestCase):
    def test_counts_regular_files_and_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "DCIM").mkdir()
            (root / "DCIM" / "A.CR2").write_bytes(b"1234")
            (root / "DCIM" / "B.JPG").write_bytes(b"12")
            result = scan_tree(root)
        self.assertEqual(result.files, 2)
        self.assertEqual(result.bytes_total, 6)


if __name__ == "__main__":
    unittest.main()
