from datetime import datetime
from pathlib import Path
import unittest

from sdbackup.backup.destination import destination_for


class DestinationPolicyTests(unittest.TestCase):
    def test_matches_existing_nas_hierarchy(self) -> None:
        result = destination_for(
            Path("/mnt/nas/Photo"),
            "Canon",
            datetime(2017, 12, 23, 10, 44),
            "AB7U0051.CR2",
        )
        self.assertEqual(
            result,
            Path("/mnt/nas/Photo/Canon/2017/2017-12-23/AB7U0051.CR2"),
        )


if __name__ == "__main__":
    unittest.main()
