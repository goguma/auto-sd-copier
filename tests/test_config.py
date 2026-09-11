from pathlib import Path
import tempfile
import unittest

from sdbackup.config import load_config


class ConfigTests(unittest.TestCase):
    def test_loads_destination_policy(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.toml"
            path.write_text(
                """
[destination]
path = "/mnt/nas/Photo"
mount_point = "/mnt/nas"
expected_source = "nas:/photos"
allowed_filesystems = ["nfs4"]
write_probe = false
""",
                encoding="utf-8",
            )
            config = load_config(path)

        self.assertEqual(config.destination.path, Path("/mnt/nas/Photo"))
        self.assertEqual(config.destination.allowed_filesystems, ("nfs4",))
        self.assertFalse(config.destination.write_probe)
        self.assertEqual(config.backup.verification, "sha256")
        self.assertTrue(config.backup.auto_resume)
        self.assertEqual(config.backup.stall_timeout_seconds, 30.0)


if __name__ == "__main__":
    unittest.main()
