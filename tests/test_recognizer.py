from pathlib import Path
import unittest

from sdbackup.storage.recognizer import recognize_device


class RecognizerTests(unittest.TestCase):
    def test_recognizes_canon_raw_card(self) -> None:
        root = Path("/card")
        files = (root / "DCIM/100CANON/AB7U0051.CR2", root / "DCIM/100CANON/AB7U0051.JPG")
        match = recognize_device(root, files)
        self.assertEqual(match.manufacturer, "Canon")
        self.assertGreaterEqual(match.confidence, 60)

    def test_unknown_for_generic_jpegs(self) -> None:
        root = Path("/card")
        match = recognize_device(root, (root / "DCIM/100MEDIA/IMG0001.JPG",))
        self.assertEqual(match.manufacturer, "Unknown")

    def test_recognizes_pentax_jpeg_directory_pattern(self) -> None:
        root = Path("/card")
        files = (root / "DCIM/100PENTX/IMGP7527.JPG",)
        match = recognize_device(root, files)
        self.assertEqual(match.manufacturer, "Pentax")
        self.assertGreaterEqual(match.confidence, 30)


if __name__ == "__main__":
    unittest.main()
