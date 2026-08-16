from __future__ import annotations

import unittest

from PIL import Image

from sdbackup.hardware.st7789 import St7789


class FakeSpi:
    max_speed_hz = 0
    mode = 0
    no_cs = False

    def __init__(self) -> None:
        self.writes: list[list[int]] = []

    def writebytes2(self, values: list[int]) -> None:
        self.writes.append(values)

    def close(self) -> None:
        pass


class FakeGpio:
    def __init__(self) -> None:
        self.values: list[tuple[int, bool]] = []

    def set(self, pin: int, active: bool) -> None:
        self.values.append((pin, active))

    def close(self) -> None:
        pass


class St7789Tests(unittest.TestCase):
    def test_initialization_turns_backlight_on(self) -> None:
        gpio = FakeGpio()
        driver = St7789(FakeSpi(), gpio, dc_pin=25, reset_pin=27, backlight_pin=24, sleep=lambda _: None)
        driver.initialize()
        self.assertEqual(gpio.values[-1], (24, True))

    def test_rgb565_pixel_encoding(self) -> None:
        spi = FakeSpi()
        driver = St7789(spi, FakeGpio(), dc_pin=25, reset_pin=27, backlight_pin=24, width=1, height=1)
        driver.display(Image.new("RGB", (1, 1), "red"))
        self.assertEqual(spi.writes[-1], [0xF8, 0x00])

    def test_full_panel_window_starts_at_origin(self) -> None:
        spi = FakeSpi()
        driver = St7789(spi, FakeGpio(), dc_pin=25, reset_pin=27, backlight_pin=24)
        driver.set_window()
        self.assertIn([0x00, 0x00, 0x00, 0xEF], spi.writes)


if __name__ == "__main__":
    unittest.main()
