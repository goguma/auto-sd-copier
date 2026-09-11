from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum


class AppPhase(StrEnum):
    BOOTING = "booting"
    CHECKING_NAS = "checking_nas"
    READY_NO_CARD = "ready_no_card"
    CARD_DETECTED = "card_detected"
    CARD_READY = "card_ready"
    MAIN_MENU = "main_menu"
    BACKUP_MENU = "backup_menu"
    DETAILS = "details"
    BACKUP_RUNNING = "backup_running"
    BACKUP_WAITING_NAS = "backup_waiting_nas"
    BACKUP_COMPLETE = "backup_complete"
    BACKUP_FAILED = "backup_failed"
    BACKUP_CANCEL_CONFIRM = "backup_cancel_confirm"
    BACKUP_CANCELLING = "backup_cancelling"
    BACKUP_CANCELLED = "backup_cancelled"
    SHUTDOWN_CONFIRM = "shutdown_confirm"
    SCANNING_CARD = "scanning_card"
    EJECTING = "ejecting"
    SAFE_TO_REMOVE = "safe_to_remove"
    NAS_OFFLINE = "nas_offline"
    ERROR = "error"
    SHUTTING_DOWN = "shutting_down"


@dataclass(frozen=True, slots=True)
class AppState:
    phase: AppPhase = AppPhase.BOOTING
    message: str = "Starting..."
    nas_connected: bool = False
    error: str | None = None
    card_label: str | None = None
    card_manufacturer: str | None = None
    files_total: int = 0
    bytes_total: int = 0
    menu_index: int = 0
    files_done: int = 0
    bytes_done: int = 0
    current_file: str | None = None
    copied_files: int = 0
    skipped_files: int = 0
    conflict_files: int = 0
    resumed: bool = False

    def transition(
        self,
        phase: AppPhase,
        *,
        message: str,
        nas_connected: bool | None = None,
        error: str | None = None,
    ) -> AppState:
        return replace(
            self,
            phase=phase,
            message=message,
            nas_connected=self.nas_connected if nas_connected is None else nas_connected,
            error=error,
        )
