import json
from pathlib import Path
import unittest

from sdbackup.storage.devices import parse_lsblk


class DeviceDetectionTests(unittest.TestCase):
    def test_only_accepts_supported_usb_partitions(self) -> None:
        payload = json.dumps({"blockdevices": [
            {"path": "/dev/mmcblk0", "type": "disk", "tran": "mmc", "children": [
                {"path": "/dev/mmcblk0p2", "type": "part", "fstype": "ext4", "size": 10, "mountpoints": ["/"]}
            ]},
            {"path": "/dev/sda", "type": "disk", "tran": "usb", "children": [
                {"path": "/dev/sda1", "type": "part", "fstype": "exfat", "size": 1234, "label": "CAMERA", "uuid": "abc", "mountpoints": [None]}
            ]},
        ]})
        result = parse_lsblk(payload)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].device, Path("/dev/sda1"))
        self.assertEqual(result[0].label, "CAMERA")


if __name__ == "__main__":
    unittest.main()
