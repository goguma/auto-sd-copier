from __future__ import annotations

from collections.abc import Callable
import time
from typing import Protocol

from PIL import Image

from sdbackup.hardware.gpio import DigitalOutputs


class SpiDevice(Protocol):
    max_speed_hz: int
    mode: int
    no_cs: bool

    def writebytes2(self, values: list[int]) -> None: ...
    def close(self) -> None: ...


class St7789:
    """Minimal ST7789 driver for the Waveshare 1.3-inch 240x240 LCD HAT."""

    def __init__(
        self,
        spi: SpiDevice,
        gpio: DigitalOutputs,
        *,
        dc_pin: int,
        reset_pin: int,
        backlight_pin: int,
        width: int = 240,
        height: int = 240,
        rotation: int = 0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if rotation not in (0, 90, 180, 270):
            raise ValueError("rotation must be 0, 90, 180, or 270")
        self.spi = spi
        self.gpio = gpio
        self.dc_pin = dc_pin
        self.reset_pin = reset_pin
        self.backlight_pin = backlight_pin
        self.width = width
        self.height = height
        self.rotation = rotation
        self.sleep = sleep

    def command(self, value: int, data: bytes = b"") -> None:
        self.gpio.set(self.dc_pin, False)
        self.spi.writebytes2([value])
        if data:
            self.gpio.set(self.dc_pin, True)
            self.spi.writebytes2(list(data))

    def reset(self) -> None:
        self.gpio.set(self.reset_pin, True)
        self.sleep(0.01)
        self.gpio.set(self.reset_pin, False)
        self.sleep(0.01)
        self.gpio.set(self.reset_pin, True)
        self.sleep(0.12)

    def initialize(self) -> None:
        self.gpio.set(self.backlight_pin, False)
        self.reset()
        self.command(0x11)  # sleep out
        self.sleep(0.12)
        self.command(0x36, bytes([self._madctl()]))
        self.command(0x3A, b"\x55")  # RGB565
        self.command(0xB2, b"\x0c\x0c\x00\x33\x33")
        self.command(0xB7, b"\x35")
        self.command(0xBB, b"\x19")
        self.command(0xC0, b"\x2c")
        self.command(0xC2, b"\x01")
        self.command(0xC3, b"\x12")
        self.command(0xC4, b"\x20")
        self.command(0xC6, b"\x0f")
        self.command(0xD0, b"\xa4\xa1")
        self.command(0xE0, b"\xd0\x04\x0d\x11\x13\x2b\x3f\x54\x4c\x18\x0d\x0b\x1f\x23")
        self.command(0xE1, b"\xd0\x04\x0c\x11\x13\x2c\x3f\x44\x51\x2f\x1f\x1f\x20\x23")
        self.command(0x21)  # display inversion on
        self.command(0x29)  # display on
        self.sleep(0.02)
        self.gpio.set(self.backlight_pin, True)

    def _madctl(self) -> int:
        # BGR plus orientation. The square panel does not swap dimensions.
        return {0: 0x00, 90: 0x60, 180: 0xC0, 270: 0xA0}[self.rotation] | 0x08

    def _window_offsets(self) -> tuple[int, int]:
        # Waveshare's 1.3-inch HAT exposes the 240x240 area at controller
        # coordinates (0, 0). Applying the common 240x240-on-240x320 offset of
        # 80 pixels leaves the first rows untouched and clips the bottom.
        return (0, 0)

    def set_window(self) -> None:
        x_offset, y_offset = self._window_offsets()
        x0, x1 = x_offset, x_offset + self.width - 1
        y0, y1 = y_offset, y_offset + self.height - 1
        self.command(0x2A, bytes([x0 >> 8, x0 & 0xFF, x1 >> 8, x1 & 0xFF]))
        self.command(0x2B, bytes([y0 >> 8, y0 & 0xFF, y1 >> 8, y1 & 0xFF]))
        self.command(0x2C)

    def display(self, image: Image.Image) -> None:
        prepared = image.convert("RGB")
        if prepared.size != (self.width, self.height):
            prepared = prepared.resize((self.width, self.height))
        pixels = prepared.load()
        payload = bytearray(self.width * self.height * 2)
        cursor = 0
        for y in range(self.height):
            for x in range(self.width):
                red, green, blue = pixels[x, y]
                value = ((red & 0xF8) << 8) | ((green & 0xFC) << 3) | (blue >> 3)
                payload[cursor] = value >> 8
                payload[cursor + 1] = value & 0xFF
                cursor += 2
        self.set_window()
        self.gpio.set(self.dc_pin, True)
        # Keep transfers small enough for spidev's default buffer on all kernels.
        for start in range(0, len(payload), 4096):
            self.spi.writebytes2(list(payload[start : start + 4096]))

    def close(self) -> None:
        self.gpio.set(self.backlight_pin, False)
        self.spi.close()
        self.gpio.close()
