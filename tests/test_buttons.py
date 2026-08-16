import unittest

from sdbackup.hardware.buttons import invert_horizontal, invert_vertical, rotate_direction


class ButtonMappingTests(unittest.TestCase):
    def test_rotates_raw_left_to_screen_down(self) -> None:
        self.assertEqual(rotate_direction("left", 90), "down")

    def test_does_not_rotate_key_buttons(self) -> None:
        self.assertEqual(rotate_direction("key1", 90), "key1")

    def test_inverts_only_vertical_directions(self) -> None:
        self.assertEqual(invert_vertical("up"), "down")
        self.assertEqual(invert_vertical("down"), "up")
        self.assertEqual(invert_vertical("left"), "left")

    def test_inverts_only_horizontal_directions(self) -> None:
        self.assertEqual(invert_horizontal("left"), "right")
        self.assertEqual(invert_horizontal("right"), "left")
        self.assertEqual(invert_horizontal("up"), "up")


if __name__ == "__main__":
    unittest.main()
