from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from threading import Event, Thread

import gpiod
from gpiod.line import Bias, Direction, Edge

from sdbackup.config import ButtonsConfig
from sdbackup.hardware.gpio import find_gpiochip


ButtonCallback = Callable[[str], None]


class GpiodButtons:
    """Active-low HAT inputs using kernel edge events and debounce."""

    def __init__(
        self,
        config: ButtonsConfig,
        callback: ButtonCallback,
        *,
        chip_path: Path | None = None,
    ) -> None:
        self._names_by_pin = {pin: name for name, pin in config.pins.items()}
        self._rotation = config.rotation
        self._invert_up_down = config.invert_up_down
        self._invert_left_right = config.invert_left_right
        settings = gpiod.LineSettings(
            direction=Direction.INPUT,
            edge_detection=Edge.FALLING,
            bias=Bias.PULL_UP,
            debounce_period=timedelta(milliseconds=config.debounce_milliseconds),
        )
        self._request = gpiod.request_lines(
            str(chip_path or find_gpiochip()),
            consumer="sdbackup-buttons",
            config={tuple(self._names_by_pin): settings},
        )
        self._callback = callback
        self._stop = Event()
        self._thread: Thread | None = None

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = Thread(target=self._run, name="gpio-buttons", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while not self._stop.is_set():
            if not self._request.wait_edge_events(timedelta(milliseconds=250)):
                continue
            for event in self._request.read_edge_events():
                if event.event_type == gpiod.EdgeEvent.Type.FALLING_EDGE:
                    name = self._names_by_pin.get(event.line_offset)
                    if name is not None:
                        mapped = rotate_direction(name, self._rotation)
                        if self._invert_up_down:
                            mapped = invert_vertical(mapped)
                        if self._invert_left_right:
                            mapped = invert_horizontal(mapped)
                        self._callback(mapped)

    def close(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)
        self._request.release()


def rotate_direction(name: str, rotation: int) -> str:
    if name not in {"up", "right", "down", "left"}:
        return name
    if rotation not in {0, 90, 180, 270}:
        raise ValueError("button rotation must be 0, 90, 180, or 270")
    directions = ("up", "right", "down", "left")
    steps = rotation // 90
    return directions[(directions.index(name) - steps) % 4]


def invert_vertical(name: str) -> str:
    return {"up": "down", "down": "up"}.get(name, name)


def invert_horizontal(name: str) -> str:
    return {"left": "right", "right": "left"}.get(name, name)
