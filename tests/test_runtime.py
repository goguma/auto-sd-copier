from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from sdbackup.backup.engine import BackupProgress
from sdbackup.backup.session import SessionStore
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


class StubDetector:
    class Partition:
        device = Path("/dev/sdz1")

    def detect(self):
        return (self.Partition(),)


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

    def test_stalled_backup_waits_without_blocking_ui(self) -> None:
        runtime, display, _ = self.make_runtime()
        runtime.detector = StubDetector()  # type: ignore[assignment]
        runtime._source_device = "/dev/sdz1"
        runtime._last_backup_progress = 10.0
        runtime.controller.state = AppState(
            phase=AppPhase.BACKUP_RUNNING,
            nas_connected=True,
            files_total=10,
            bytes_total=100,
        )

        runtime._check_backup_health(now=41.0)

        self.assertEqual(runtime.controller.state.phase, AppPhase.BACKUP_WAITING_NAS)
        self.assertFalse(runtime.controller.state.nas_connected)
        self.assertIsNotNone(display.last_view)
        assert display.last_view is not None
        self.assertEqual(display.last_view.phase, AppPhase.BACKUP_WAITING_NAS)

    def test_progress_automatically_leaves_waiting_state(self) -> None:
        runtime, _, _ = self.make_runtime()
        runtime.controller.state = AppState(
            phase=AppPhase.BACKUP_WAITING_NAS,
            nas_connected=False,
            files_total=10,
            bytes_total=100,
        )

        runtime._show_backup_progress(BackupProgress(3, 10, 30, 100, "A.ARW"))

        self.assertEqual(runtime.controller.state.phase, AppPhase.BACKUP_RUNNING)
        self.assertTrue(runtime.controller.state.nas_connected)
        self.assertEqual(runtime.controller.state.files_done, 3)

    def test_matching_card_is_automatically_resumed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            session_dir = Path(directory) / "sessions"
            config = Config(
                AppConfig(), DisplayConfig(), ButtonsConfig(enabled=False),
                DestinationConfig(), SourceConfig(),
                BackupConfig(session_directory=session_dir),
            )
            controller = AppController(MemoryDisplay(), StubNas())  # type: ignore[arg-type]
            controller.state = AppState(phase=AppPhase.CARD_READY, nas_connected=True)
            runtime = ApplianceRuntime(config, controller)
            runtime._scan_paths = (Path("/card/A.ARW"),)
            runtime._source_fingerprint = "same-card"
            store = SessionStore(session_dir)
            record = store.start(
                source_label=None,
                manufacturer="Sony",
                files_total=1,
                bytes_total=1,
                source_fingerprint="same-card",
                mirror=False,
            )
            store.recover_interrupted()

            with patch.object(runtime, "_start_backup") as start:
                runtime._maybe_auto_resume()

            start.assert_called_once()
            self.assertEqual(start.call_args.kwargs["resume"].session_id, record.session_id)

    def test_cancel_waits_for_worker_before_offering_eject(self) -> None:
        runtime, _, _ = self.make_runtime()
        runtime.controller.state = AppState(
            phase=AppPhase.BACKUP_CANCEL_CONFIRM,
            menu_index=1,
            nas_connected=False,
        )

        runtime._handle_button("press")

        self.assertTrue(runtime._backup_cancel.is_set())
        self.assertEqual(runtime.controller.state.phase, AppPhase.BACKUP_CANCELLING)


if __name__ == "__main__":
    unittest.main()
