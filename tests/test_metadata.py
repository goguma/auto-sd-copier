from datetime import datetime
import os
from pathlib import Path
import tempfile
import unittest

from sdbackup.backup.metadata import capture_datetime


class MetadataTests(unittest.TestCase):
    def test_falls_back_to_file_mtime(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plain.jpg"
            path.write_bytes(b"not exif")
            timestamp = datetime(2020, 2, 3, 4, 5, 6).timestamp()
            os.utime(path, (timestamp, timestamp))
            result = capture_datetime(path)
        self.assertEqual(result, datetime.fromtimestamp(timestamp))


if __name__ == "__main__":
    unittest.main()
