from __future__ import annotations

from collections.abc import Callable
from threading import Event

import pyudev


class UdevBlockMonitor:
    def __init__(self, callback: Callable[[], None]) -> None:
        monitor = pyudev.Monitor.from_netlink(pyudev.Context())
        monitor.filter_by(subsystem="block")
        self._observer = pyudev.MonitorObserver(
            monitor,
            callback=lambda device: callback()
            if device.action in {"add", "remove", "change"}
            else None,
            name="sdbackup-udev",
        )

    def start(self) -> None:
        self._observer.start()

    def close(self) -> None:
        self._observer.stop()
