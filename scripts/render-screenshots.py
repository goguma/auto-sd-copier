#!/usr/bin/env python3
"""Render documentation screenshots with the same code used by the LCD."""

from __future__ import annotations

from pathlib import Path

from sdbackup.hardware.display import render_view
from sdbackup.state import AppPhase, AppState
from sdbackup.ui.view import view_from_state


OUTPUT_DIRECTORY = Path("docs/screenshots")

CARD = {
    "nas_connected": True,
    "card_label": "K-1",
    "card_manufacturer": "Pentax",
    "files_total": 37,
    "bytes_total": 86_857_295,
}


SCREENS = {
    "01-booting.jpg": AppState(
        phase=AppPhase.BOOTING,
        message="Starting...",
    ),
    "02-ready-no-card.jpg": AppState(
        phase=AppPhase.READY_NO_CARD,
        message="Insert SD Card",
        nas_connected=True,
    ),
    "03-card-ready.jpg": AppState(
        phase=AppPhase.CARD_READY,
        **CARD,
    ),
    "04-backup-menu.jpg": AppState(
        phase=AppPhase.BACKUP_MENU,
        **CARD,
    ),
    "05-details.jpg": AppState(
        phase=AppPhase.DETAILS,
        **CARD,
    ),
    "06-backup-running.jpg": AppState(
        phase=AppPhase.BACKUP_RUNNING,
        files_done=21,
        bytes_done=55_588_669,
        current_file="IMGP7550.JPG",
        **CARD,
    ),
    "07-cancel-confirm.jpg": AppState(
        phase=AppPhase.BACKUP_CANCEL_CONFIRM,
        **CARD,
    ),
    "08-backup-complete.jpg": AppState(
        phase=AppPhase.BACKUP_COMPLETE,
        copied_files=37,
        skipped_files=0,
        conflict_files=0,
        **CARD,
    ),
    "09-backup-failed.jpg": AppState(
        phase=AppPhase.BACKUP_FAILED,
        error="NAS disconnected",
        **CARD,
    ),
    "10-backup-cancelled.jpg": AppState(
        phase=AppPhase.BACKUP_CANCELLED,
        **CARD,
    ),
    "11-safe-to-remove.jpg": AppState(
        phase=AppPhase.SAFE_TO_REMOVE,
        message="Safe to remove SD",
        nas_connected=True,
    ),
    "12-shutdown-confirm.jpg": AppState(
        phase=AppPhase.SHUTDOWN_CONFIRM,
        message="Power off device?",
        nas_connected=True,
    ),
    "13-shutting-down.jpg": AppState(
        phase=AppPhase.SHUTTING_DOWN,
        message="Please wait...",
        nas_connected=True,
    ),
    "14-nas-offline.jpg": AppState(
        phase=AppPhase.NAS_OFFLINE,
        message="Check NAS connection",
        error="Destination is not writable",
    ),
}


def main() -> None:
    OUTPUT_DIRECTORY.mkdir(parents=True, exist_ok=True)
    expected = set(SCREENS)
    for old_file in OUTPUT_DIRECTORY.glob("*.jpg"):
        if old_file.name not in expected:
            old_file.unlink()
    for filename, state in SCREENS.items():
        image = render_view(view_from_state(state))
        image.save(
            OUTPUT_DIRECTORY / filename,
            format="JPEG",
            quality=95,
            optimize=True,
            subsampling=0,
        )
        print(OUTPUT_DIRECTORY / filename)


if __name__ == "__main__":
    main()
