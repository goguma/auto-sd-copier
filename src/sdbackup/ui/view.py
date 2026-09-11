from __future__ import annotations

from dataclasses import dataclass

from sdbackup.state import AppPhase, AppState


@dataclass(frozen=True, slots=True)
class ViewModel:
    phase: AppPhase
    title: str
    message: str
    status: str = ""
    error: str | None = None
    progress: float | None = None
    menu_items: tuple[str, ...] = ()
    menu_index: int = 0
    back_hint: bool = False


def view_from_state(state: AppState) -> ViewModel:
    titles = {
        AppPhase.BOOTING: "SD BACKUP",
        AppPhase.CHECKING_NAS: "INITIALIZING",
        AppPhase.READY_NO_CARD: "READY",
        AppPhase.CARD_DETECTED: "SD CARD",
        AppPhase.CARD_READY: "CARD READY",
        AppPhase.MAIN_MENU: "MENU",
        AppPhase.BACKUP_MENU: "BACKUP",
        AppPhase.DETAILS: "DETAILS",
        AppPhase.BACKUP_RUNNING: "BACKING UP",
        AppPhase.BACKUP_WAITING_NAS: "WAITING FOR NAS",
        AppPhase.BACKUP_COMPLETE: "COMPLETE",
        AppPhase.BACKUP_FAILED: "BACKUP FAILED",
        AppPhase.BACKUP_CANCEL_CONFIRM: "CANCEL BACKUP?",
        AppPhase.BACKUP_CANCELLING: "CANCELLING",
        AppPhase.BACKUP_CANCELLED: "CANCELLED",
        AppPhase.SHUTDOWN_CONFIRM: "SHUTDOWN?",
        AppPhase.SCANNING_CARD: "SCANNING",
        AppPhase.EJECTING: "EJECTING SD",
        AppPhase.SAFE_TO_REMOVE: "SD EJECTED",
        AppPhase.NAS_OFFLINE: "NAS OFFLINE",
        AppPhase.ERROR: "ERROR",
        AppPhase.SHUTTING_DOWN: "SHUTTING DOWN",
    }
    menu_items: tuple[str, ...] = ()
    message = state.message
    if state.phase == AppPhase.READY_NO_CARD:
        menu_items = ("Shutdown",)
    elif state.phase in (AppPhase.CARD_READY, AppPhase.MAIN_MENU):
        menu_items = ("Backup", "Shutdown")
        if state.files_total:
            gib = state.bytes_total / (1024**3)
            maker = state.card_manufacturer or "Unknown"
            message = f"{maker}  {state.files_total:,} files\n{gib:.1f} GiB"
    elif state.phase == AppPhase.BACKUP_MENU:
        menu_items = ("Start Backup", "Details", "Eject SD")
        message = "Select an action"
    elif state.phase == AppPhase.DETAILS:
        gib = state.bytes_total / (1024**3)
        message = (
            f"Label: {state.card_label or '-'}\n"
            f"Camera: {state.card_manufacturer or 'Unknown'}\n"
            f"Files: {state.files_total:,}\nSize: {gib:.2f} GiB"
        )
    elif state.phase in (AppPhase.BACKUP_RUNNING, AppPhase.BACKUP_WAITING_NAS):
        percent = (state.bytes_done / state.bytes_total * 100) if state.bytes_total else 0
        if state.phase == AppPhase.BACKUP_WAITING_NAS:
            message = (
                "Connection stalled\n"
                f"Auto-resume enabled\n{state.files_done}/{state.files_total}  {percent:.0f}%"
            )
        else:
            message = (
                f"{state.current_file or 'Preparing...'}\n"
                f"{state.files_done}/{state.files_total} files\n{percent:.0f}%"
            )
    elif state.phase == AppPhase.BACKUP_COMPLETE:
        message = (
            f"Copied {state.copied_files}  Skipped {state.skipped_files}\n"
            f"Conflicts {state.conflict_files}"
        )
        menu_items = ("Eject SD", "Back")
    elif state.phase == AppPhase.BACKUP_FAILED:
        message = state.error or "Backup failed"
        menu_items = ("Retry", "Back")
    elif state.phase == AppPhase.BACKUP_CANCEL_CONFIRM:
        menu_items = ("Continue", "Cancel Backup")
        message = "Current file may stop"
    elif state.phase == AppPhase.BACKUP_CANCELLING:
        message = state.message or "Waiting for current I/O"
    elif state.phase == AppPhase.BACKUP_CANCELLED:
        menu_items = ("Eject SD", "Back")
        message = "Incomplete backup saved"
    elif state.phase == AppPhase.SHUTDOWN_CONFIRM:
        menu_items = ("Cancel", "Power Off")
        message = "Power off device?"
    return ViewModel(
        phase=state.phase,
        title=titles[state.phase],
        message=message,
        status="NAS: Connected" if state.nas_connected else "NAS: Disconnected",
        error=state.error,
        progress=(state.bytes_done / state.bytes_total)
        if state.phase in (AppPhase.BACKUP_RUNNING, AppPhase.BACKUP_WAITING_NAS)
        and state.bytes_total
        else None,
        menu_items=menu_items,
        menu_index=state.menu_index,
        back_hint=state.phase in (
            AppPhase.BACKUP_MENU,
            AppPhase.DETAILS,
        ),
    )
