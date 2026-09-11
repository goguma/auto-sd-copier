from __future__ import annotations

from sdbackup.hardware.display import Display
from sdbackup.state import AppPhase, AppState
from sdbackup.system.nas import NasHealthChecker
from sdbackup.ui.view import view_from_state


class AppController:
    def __init__(self, display: Display, nas: NasHealthChecker) -> None:
        self.display = display
        self.nas = nas
        self.state = AppState()

    def render(self) -> None:
        self.display.show(view_from_state(self.state))

    def initialize(self, *, check_nas: bool = True) -> AppState:
        self.render()
        self.state = self.state.transition(
            AppPhase.CHECKING_NAS,
            message="Checking NAS...",
            nas_connected=False,
        )
        self.render()
        return self.refresh_nas() if check_nas else self.state

    def apply_nas_status(self, status: NasStatus) -> AppState:
        if status.ready:
            self.state = self.state.transition(
                AppPhase.READY_NO_CARD,
                message="Insert SD Card",
                nas_connected=True,
            )
        else:
            self.state = self.state.transition(
                AppPhase.NAS_OFFLINE,
                message="Check NAS connection",
                nas_connected=False,
                error=status.message,
            )
        self.render()
        return self.state

    def refresh_nas(self) -> AppState:
        return self.apply_nas_status(self.nas.check())
