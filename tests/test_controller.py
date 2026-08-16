import unittest

from sdbackup.controller import AppController
from sdbackup.hardware.display import MemoryDisplay
from sdbackup.state import AppPhase
from sdbackup.system.nas import NasStatus


class StubNasChecker:
    def __init__(self, ready: bool) -> None:
        self.ready = ready

    def check(self) -> NasStatus:
        return NasStatus(self.ready, "NAS connected" if self.ready else "offline")


class ControllerTests(unittest.TestCase):
    def test_reaches_ready_when_nas_is_available(self) -> None:
        display = MemoryDisplay()
        controller = AppController(display, StubNasChecker(True))  # type: ignore[arg-type]
        state = controller.initialize()

        self.assertEqual(state.phase, AppPhase.READY_NO_CARD)
        self.assertTrue(state.nas_connected)
        self.assertEqual([view.phase for view in display.history], [
            AppPhase.BOOTING,
            AppPhase.CHECKING_NAS,
            AppPhase.READY_NO_CARD,
        ])

    def test_shows_offline_error(self) -> None:
        display = MemoryDisplay()
        controller = AppController(display, StubNasChecker(False))  # type: ignore[arg-type]
        state = controller.initialize()

        self.assertEqual(state.phase, AppPhase.NAS_OFFLINE)
        self.assertEqual(state.error, "offline")


if __name__ == "__main__":
    unittest.main()
