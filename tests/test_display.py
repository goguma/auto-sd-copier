import unittest

from sdbackup.hardware.display import render_view
from sdbackup.state import AppPhase
from sdbackup.ui.view import ViewModel


class DisplayTests(unittest.TestCase):
    def test_renders_lcd_sized_image(self) -> None:
        image = render_view(
            ViewModel(AppPhase.READY_NO_CARD, "READY", "Insert SD Card", "NAS: Connected")
        )
        self.assertEqual(image.size, (240, 240))

    def test_no_card_view_has_shutdown_menu(self) -> None:
        from sdbackup.state import AppState
        from sdbackup.ui.view import view_from_state

        view = view_from_state(
            AppState(phase=AppPhase.READY_NO_CARD, nas_connected=True)
        )
        self.assertEqual(view.menu_items, ("Shutdown",))

    def test_renders_backup_submenu_without_changing_canvas(self) -> None:
        image = render_view(
            ViewModel(
                AppPhase.BACKUP_MENU,
                "BACKUP",
                "Pentax\n16 files  0.6 GiB",
                "NAS: Connected",
                menu_items=("Start Backup", "Details", "Eject SD"),
                menu_index=2,
                back_hint=True,
            )
        )
        self.assertEqual(image.size, (240, 240))

    def test_waiting_for_nas_keeps_progress_visible(self) -> None:
        from sdbackup.state import AppState
        from sdbackup.ui.view import view_from_state

        view = view_from_state(
            AppState(
                phase=AppPhase.BACKUP_WAITING_NAS,
                files_done=7,
                files_total=10,
                bytes_done=70,
                bytes_total=100,
            )
        )
        self.assertEqual(view.title, "WAITING FOR NAS")
        self.assertEqual(view.progress, 0.7)
        self.assertIn("Auto-resume", view.message)


if __name__ == "__main__":
    unittest.main()
