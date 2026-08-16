from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Protocol

import gpiod
from gpiod.line import Direction, Value


class DigitalOutputs(Protocol):
    def set(self, pin: int, active: bool) -> None: ...
    def close(self) -> None: ...


def find_gpiochip() -> Path:
    """Find the SoC GPIO chip rather than an expander or firmware chip."""
    candidates = sorted(Path("/dev").glob("gpiochip*"))
    for path in candidates:
        try:
            with gpiod.Chip(str(path)) as chip:
                info = chip.get_info()
                if info.num_lines >= 28 and (
                    "pinctrl" in info.label.lower() or "bcm" in info.label.lower()
                ):
                    return path
        except OSError:
            continue
    if candidates:
        return candidates[0]
    raise FileNotFoundError("No /dev/gpiochip device; GPIO is unavailable")


class GpiodOutputs:
    def __init__(self, pins: Iterable[int], *, chip_path: Path | None = None) -> None:
        pin_list = tuple(dict.fromkeys(pins))
        if not pin_list:
            raise ValueError("At least one GPIO output is required")
        self._request = gpiod.request_lines(
            str(chip_path or find_gpiochip()),
            consumer="sdbackup-display",
            config={
                pin: gpiod.LineSettings(
                    direction=Direction.OUTPUT,
                    output_value=Value.INACTIVE,
                )
                for pin in pin_list
            },
        )

    def set(self, pin: int, active: bool) -> None:
        self._request.set_value(pin, Value.ACTIVE if active else Value.INACTIVE)

    def close(self) -> None:
        self._request.release()
