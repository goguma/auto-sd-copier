from pathlib import Path
import unittest

from sdbackup.config import Config, AppConfig, BackupConfig, ButtonsConfig, DestinationConfig, DisplayConfig, SourceConfig
from sdbackup.controller import AppController
from sdbackup.hardware.display import MemoryDisplay
from sdbackup.runtime import ApplianceRuntime
from sdbackup.state import AppPhase, AppState
from sdbackup.system.nas import NasStatus


class StubNas:
    def check(self) -> NasStatus:
        return NasStatus(True, "ready")


class StubMounter:
    def __init__(self) -> None:
        self.unmounted = False

    def unmount(self) -> None:
        self.unmounted = True


class RuntimeMenuTests(unittest.TestCase):
    def make_runtime(self) -> tuple[ApplianceRuntime, MemoryDisplay, StubMounter]:
        config = Config(
            AppConfig(), DisplayConfig(), ButtonsConfig(enabled=False),
            DestinationConfig(), SourceConfig(), BackupConfig(),
        )
        display = MemoryDisplay()
        controller = AppController(display, StubNas())  # type: ignore[arg-type]
        controller.state = AppState(phase=AppPhase.CARD_READY, nas_connected=True)
        runtime = ApplianceRuntime(config, controller)
        mounter = StubMounter()
        runtime.mounter = mounter  # type: ignore[assignment]
        return runtime, display, mounter

    def test_down_moves_through_main_menu_items(self) -> None:
        runtime, _, _ = self.make_runtime()
        runtime._handle_button("down")
        self.assertEqual(runtime.controller.state.menu_index, 1)

    def test_pressing_backup_opens_submenu(self) -> None:
        runtime, _, _ = self.make_runtime()
        runtime._handle_button("press")
        self.assertEqual(runtime.controller.state.phase, AppPhase.BACKUP_MENU)
        self.assertEqual(runtime.controller.state.menu_index, 0)

    def test_left_returns_from_backup_submenu(self) -> None:
        runtime, _, _ = self.make_runtime()
        runtime.controller.state = AppState(
            phase=AppPhase.BACKUP_MENU, menu_index=1, nas_connected=True
        )
        runtime._handle_button("left")
        self.assertEqual(runtime.controller.state.phase, AppPhase.CARD_READY)
        self.assertEqual(runtime.controller.state.menu_index, 0)

    def test_pressing_eject_unmounts_and_marks_safe(self) -> None:
        runtime, _, mounter = self.make_runtime()
        runtime.controller.state = AppState(
            phase=AppPhase.BACKUP_MENU, menu_index=2, nas_connected=True
        )
        runtime._handle_button("press")
        self.assertTrue(mounter.unmounted)
        self.assertEqual(runtime.controller.state.phase, AppPhase.SAFE_TO_REMOVE)

    def test_complete_screen_defaults_to_eject(self) -> None:
        runtime, _, mounter = self.make_runtime()
        runtime.controller.state = AppState(
            phase=AppPhase.BACKUP_COMPLETE, menu_index=0, nas_connected=True
        )
        runtime._handle_button("press")
        self.assertTrue(mounter.unmounted)
        self.assertEqual(runtime.controller.state.phase, AppPhase.SAFE_TO_REMOVE)

    def test_complete_screen_back_returns_to_backup_menu(self) -> None:
        runtime, _, _ = self.make_runtime()
        runtime.controller.state = AppState(
            phase=AppPhase.BACKUP_COMPLETE, menu_index=1, nas_connected=True
        )
        runtime._handle_button("press")
        self.assertEqual(runtime.controller.state.phase, AppPhase.BACKUP_MENU)

    def test_failed_screen_back_returns_to_backup_menu(self) -> None:
        runtime, _, _ = self.make_runtime()
        runtime.controller.state = AppState(
            phase=AppPhase.BACKUP_FAILED, menu_index=1, nas_connected=True
        )
        runtime._handle_button("press")
        self.assertEqual(runtime.controller.state.phase, AppPhase.BACKUP_MENU)

    def test_no_card_screen_can_open_shutdown_confirmation(self) -> None:
        runtime, _, _ = self.make_runtime()
        runtime.controller.state = AppState(
            phase=AppPhase.READY_NO_CARD, nas_connected=True
        )
        runtime._handle_button("press")
        self.assertEqual(runtime.controller.state.phase, AppPhase.SHUTDOWN_CONFIRM)
        self.assertEqual(runtime.controller.state.menu_index, 0)

    def test_cancel_shutdown_without_card_returns_to_ready(self) -> None:
        runtime, _, _ = self.make_runtime()
        runtime.controller.state = AppState(
            phase=AppPhase.SHUTDOWN_CONFIRM, menu_index=0, nas_connected=True
        )
        runtime._handle_button("press")
        self.assertEqual(runtime.controller.state.phase, AppPhase.READY_NO_CARD)


if __name__ == "__main__":
    unittest.main()
