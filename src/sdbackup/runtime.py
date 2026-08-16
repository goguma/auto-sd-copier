from __future__ import annotations

from dataclasses import replace
import logging
from queue import Empty, Queue
import signal
from threading import Event, Thread
import time
from typing import Any

from sdbackup.config import Config
from sdbackup.controller import AppController
from sdbackup.hardware.buttons import GpiodButtons
from sdbackup.state import AppPhase
from sdbackup.storage.devices import SourceDetector
from sdbackup.storage.monitor import UdevBlockMonitor
from sdbackup.storage.mount import SourceMountError, SourceMounter
from sdbackup.storage.scanner import scan_tree
from sdbackup.storage.recognizer import recognize_device
from sdbackup.backup.engine import BackupEngine, BackupError, BackupProgress, BackupResult, media_files
from sdbackup.backup.session import SessionRecord, SessionStore, cleanup_partial_files
from sdbackup.system.power import PowerController


LOG = logging.getLogger(__name__)


class ApplianceRuntime:
    def __init__(self, config: Config, controller: AppController) -> None:
        self.config = config
        self.controller = controller
        self.events: Queue[tuple[str, Any]] = Queue()
        self.stop_event = Event()
        self.detector = SourceDetector()
        self.mounter = SourceMounter(config.source.mount_point)
        self.buttons: GpiodButtons | None = None
        self.monitor: UdevBlockMonitor | None = None
        self._last_devices: tuple[str, ...] = ()
        self._scan_paths: tuple[Any, ...] = ()
        self._backup_thread: Thread | None = None
        self._backup_cancel = Event()
        self._session_store = SessionStore(
            config.backup.session_directory,
            config.destination.path / ".sdbackup-sessions",
        )
        self._session: SessionRecord | None = None
        self._source_device: str | None = None
        self.power = PowerController()

    def request_stop(self, *_: object) -> None:
        self.stop_event.set()

    def run(self) -> None:
        signal.signal(signal.SIGTERM, self.request_stop)
        signal.signal(signal.SIGINT, self.request_stop)
        self.controller.initialize()
        recovered = self._session_store.recover_interrupted()
        if recovered:
            LOG.warning("Marked %d interrupted backup session(s)", recovered)
        if self.controller.state.nas_connected:
            cleaned = cleanup_partial_files(self.config.destination.path)
            if cleaned:
                LOG.warning("Removed %d incomplete partial file(s)", cleaned)
        if self.config.buttons.enabled:
            self.buttons = GpiodButtons(
                self.config.buttons,
                lambda name: self.events.put(("button", name)),
            )
            self.buttons.start()
        self.monitor = UdevBlockMonitor(lambda: self.events.put(("media", None)))
        self.monitor.start()
        self._refresh_media()
        next_health_check = time.monotonic() + self.config.app.health_check_interval_seconds
        try:
            while not self.stop_event.is_set():
                timeout = max(0.0, next_health_check - time.monotonic())
                try:
                    event, value = self.events.get(timeout=min(timeout, 0.5))
                    if event == "button" and value:
                        self._handle_button(value)
                    elif event == "media":
                        self._refresh_media()
                    elif event == "backup_progress":
                        self._show_backup_progress(value)
                    elif event == "backup_complete":
                        self._show_backup_complete(value)
                    elif event == "backup_failed":
                        self._show_backup_failed(str(value))
                    elif event == "backup_cancelled":
                        self._show_backup_cancelled(str(value))
                except Empty:
                    pass
                if time.monotonic() >= next_health_check:
                    if self.controller.state.phase in (
                        AppPhase.BACKUP_RUNNING,
                        AppPhase.BACKUP_CANCEL_CONFIRM,
                    ):
                        if not self._source_still_present():
                            self._backup_cancel.set()
                            self._show_backup_failed("SD card removed during backup")
                        else:
                            nas_status = self.controller.nas.check()
                            if not nas_status.ready:
                                self._backup_cancel.set()
                                self._show_backup_failed("NAS disconnected during backup")
                    if self.controller.state.phase in (
                        AppPhase.READY_NO_CARD,
                        AppPhase.NAS_OFFLINE,
                    ):
                        self.controller.refresh_nas()
                    next_health_check = time.monotonic() + self.config.app.health_check_interval_seconds
        finally:
            if self.monitor:
                self.monitor.close()
            if self.buttons:
                self.buttons.close()

    def _refresh_media(self) -> None:
        partitions = self.detector.detect()
        devices = tuple(str(item.device) for item in partitions)
        if self.controller.state.phase in (
            AppPhase.BACKUP_RUNNING,
            AppPhase.BACKUP_CANCEL_CONFIRM,
        ) and self._source_device not in devices:
            self._backup_cancel.set()
            self._show_backup_failed("SD card removed during backup")
            self._last_devices = devices
            return
        if devices == self._last_devices:
            return
        self._last_devices = devices
        if partitions:
            partition = partitions[0]
            self._source_device = str(partition.device)
            self.controller.state = replace(
                self.controller.state,
                phase=AppPhase.CARD_DETECTED,
                message=partition.label or partition.device.name,
                card_label=partition.label,
            )
            self.controller.render()
            try:
                source_root = self.mounter.mount_read_only(partition)
                self.controller.state = replace(
                    self.controller.state,
                    phase=AppPhase.SCANNING_CARD,
                    message="Reading files...",
                )
                self.controller.render()
                result = scan_tree(source_root)
                self._scan_paths = result.paths
                match = recognize_device(source_root, result.paths, partition.label)
                backup_candidates = media_files(result.paths)
                backup_bytes = sum(path.stat().st_size for path in backup_candidates)
                self.controller.state = replace(
                    self.controller.state,
                    phase=AppPhase.CARD_READY,
                    message=f"{match.manufacturer} ({match.confidence}%)",
                    card_manufacturer=match.manufacturer,
                    files_total=len(backup_candidates),
                    bytes_total=backup_bytes,
                    menu_index=0,
                    error=None,
                )
            except SourceMountError as exc:
                LOG.exception("Unable to prepare source media")
                self.controller.state = replace(
                    self.controller.state,
                    phase=AppPhase.ERROR,
                    message="SD mount failed",
                    error=str(exc),
                )
        else:
            try:
                self.mounter.unmount()
            except SourceMountError:
                LOG.exception("Unable to unmount source media")
            self.controller.state = replace(
                self.controller.state,
                phase=AppPhase.READY_NO_CARD,
                message="Insert SD Card",
                card_label=None,
                card_manufacturer=None,
                files_total=0,
                bytes_total=0,
            )
            self._scan_paths = ()
            self._source_device = None
        self.controller.render()

    def _handle_button(self, name: str) -> None:
        LOG.info("Button pressed: %s", name)
        state = self.controller.state
        if state.phase == AppPhase.READY_NO_CARD:
            if name in {"press", "key3"}:
                self.controller.state = replace(
                    state, phase=AppPhase.SHUTDOWN_CONFIRM, menu_index=0
                )
                self.controller.render()
            return
        if state.phase in (AppPhase.CARD_READY, AppPhase.MAIN_MENU, AppPhase.BACKUP_MENU):
            menu_count = 3 if state.phase == AppPhase.BACKUP_MENU else 2
            if name == "up":
                self.controller.state = replace(
                    state, menu_index=(state.menu_index - 1) % menu_count
                )
            elif name == "down":
                self.controller.state = replace(
                    state, menu_index=(state.menu_index + 1) % menu_count
                )
            elif name in {"left", "key1"} and state.phase == AppPhase.BACKUP_MENU:
                self.controller.state = replace(
                    state, phase=AppPhase.CARD_READY, menu_index=0
                )
            elif (
                name == "press"
                and state.phase in (AppPhase.CARD_READY, AppPhase.MAIN_MENU)
                and state.menu_index == 0
            ):
                self.controller.state = replace(
                    state, phase=AppPhase.BACKUP_MENU, menu_index=0
                )
            elif name == "press" and state.phase == AppPhase.BACKUP_MENU and state.menu_index == 2:
                self._eject_media()
                return
            elif name == "press" and state.phase == AppPhase.BACKUP_MENU and state.menu_index == 0:
                self._start_backup()
                return
            elif name == "press" and state.phase == AppPhase.BACKUP_MENU and state.menu_index == 1:
                self.controller.state = replace(state, phase=AppPhase.DETAILS, menu_index=0)
            elif (
                name == "press"
                and state.phase in (AppPhase.CARD_READY, AppPhase.MAIN_MENU)
                and state.menu_index == 1
            ):
                self.controller.state = replace(
                    state, phase=AppPhase.SHUTDOWN_CONFIRM, menu_index=0
                )
            self.controller.render()
        elif state.phase == AppPhase.DETAILS and name in {"left", "key1", "press"}:
            self.controller.state = replace(state, phase=AppPhase.BACKUP_MENU, menu_index=1)
            self.controller.render()
        elif state.phase == AppPhase.SHUTDOWN_CONFIRM:
            if name in {"up", "down"}:
                self.controller.state = replace(state, menu_index=1 - state.menu_index)
                self.controller.render()
            elif name in {"left", "key1"} or (name == "press" and state.menu_index == 0):
                return_phase = (
                    AppPhase.CARD_READY if self._scan_paths else AppPhase.READY_NO_CARD
                )
                self.controller.state = replace(
                    state, phase=return_phase, menu_index=0
                )
                self.controller.render()
            elif name == "press" and state.menu_index == 1:
                self._power_off()
        elif state.phase == AppPhase.BACKUP_RUNNING and name in {"left", "key3"}:
            self.controller.state = replace(
                state, phase=AppPhase.BACKUP_CANCEL_CONFIRM, menu_index=0
            )
            self.controller.render()
        elif state.phase == AppPhase.BACKUP_CANCEL_CONFIRM:
            if name in {"up", "down"}:
                self.controller.state = replace(state, menu_index=1 - state.menu_index)
                self.controller.render()
            elif name in {"left", "key1"} or (name == "press" and state.menu_index == 0):
                self.controller.state = replace(state, phase=AppPhase.BACKUP_RUNNING)
                self.controller.render()
            elif name == "press" and state.menu_index == 1:
                self._backup_cancel.set()
                self.controller.state = replace(
                    state, phase=AppPhase.BACKUP_CANCELLED, menu_index=0
                )
                self.controller.render()
        elif state.phase == AppPhase.BACKUP_COMPLETE:
            if name in {"up", "down"}:
                self.controller.state = replace(state, menu_index=1 - state.menu_index)
                self.controller.render()
            elif name == "press" and state.menu_index == 0:
                self._eject_media()
            elif name in {"left", "key1"} or (name == "press" and state.menu_index == 1):
                self.controller.state = replace(state, phase=AppPhase.BACKUP_MENU, menu_index=0)
                self.controller.render()
        elif state.phase == AppPhase.BACKUP_FAILED:
            if name in {"up", "down"}:
                self.controller.state = replace(state, menu_index=1 - state.menu_index)
                self.controller.render()
            elif name == "press" and state.menu_index == 0:
                self._start_backup()
            elif name in {"left", "key1"} or (name == "press" and state.menu_index == 1):
                self.controller.state = replace(state, phase=AppPhase.BACKUP_MENU, menu_index=0)
                self.controller.render()
        elif state.phase == AppPhase.BACKUP_CANCELLED:
            if name in {"up", "down"}:
                self.controller.state = replace(state, menu_index=1 - state.menu_index)
                self.controller.render()
            elif name == "press" and state.menu_index == 0:
                self._eject_media()
            elif name in {"left", "key1"} or (name == "press" and state.menu_index == 1):
                self.controller.state = replace(state, phase=AppPhase.BACKUP_MENU, menu_index=0)
                self.controller.render()

    def _start_backup(self) -> None:
        if self._backup_thread and self._backup_thread.is_alive():
            return
        nas_status = self.controller.nas.check()
        if not nas_status.ready:
            self._show_backup_failed(nas_status.message)
            return
        candidates = media_files(self._scan_paths)  # type: ignore[arg-type]
        if not candidates:
            self._show_backup_failed("No supported media files")
            return
        self._backup_cancel.clear()
        total_bytes = sum(path.stat().st_size for path in candidates)
        self.controller.state = replace(
            self.controller.state,
            phase=AppPhase.BACKUP_RUNNING,
            message="Preparing...",
            files_total=len(candidates),
            bytes_total=total_bytes,
            files_done=0,
            bytes_done=0,
            current_file=None,
            error=None,
        )
        self.controller.render()
        self._session = self._session_store.start(
            source_label=self.controller.state.card_label,
            manufacturer=self.controller.state.card_manufacturer or "Unknown",
            files_total=len(candidates),
            bytes_total=total_bytes,
        )
        self._backup_thread = Thread(target=self._backup_worker, name="backup-worker", daemon=True)
        self._backup_thread.start()

    def _backup_worker(self) -> None:
        try:
            engine = BackupEngine(chunk_size=self.config.backup.chunk_size_mib * 1024 * 1024)
            result = engine.copy(
                self.config.source.mount_point,
                self._scan_paths,  # type: ignore[arg-type]
                self.config.destination.path,
                self.controller.state.card_manufacturer or "Unknown",
                lambda progress: self.events.put(("backup_progress", progress)),
                self._backup_cancel,
            )
            self.events.put(("backup_complete", result))
        except BackupError as exc:
            if self._backup_cancel.is_set() and "cancelled" in str(exc).lower():
                self.events.put(("backup_cancelled", str(exc)))
            else:
                LOG.exception("Backup failed")
                self.events.put(("backup_failed", str(exc)))
        except Exception as exc:
            LOG.exception("Backup failed")
            self.events.put(("backup_failed", str(exc)))

    def _show_backup_progress(self, progress: BackupProgress) -> None:
        self.controller.state = replace(
            self.controller.state,
            files_done=progress.files_done,
            files_total=progress.files_total,
            bytes_done=progress.bytes_done,
            bytes_total=progress.bytes_total,
            current_file=progress.current_file.rsplit("/", 1)[-1][:24],
        )
        self.controller.render()

    def _show_backup_complete(self, result: BackupResult) -> None:
        if self._session:
            self._session_store.finish(
                self._session,
                status="complete",
                copied=result.copied,
                skipped=result.skipped,
                conflicts=result.conflicts,
            )
            self._session = None
        self.controller.state = replace(
            self.controller.state,
            phase=AppPhase.BACKUP_COMPLETE,
            copied_files=result.copied,
            skipped_files=result.skipped,
            conflict_files=result.conflicts,
            current_file=None,
        )
        self.controller.render()

    def _show_backup_failed(self, message: str) -> None:
        if self._session:
            status = "cancelled" if self._backup_cancel.is_set() else "failed"
            self._session_store.finish(self._session, status=status, error=message)
            self._session = None
        self.controller.state = replace(
            self.controller.state,
            phase=AppPhase.BACKUP_FAILED,
            error=message,
            current_file=None,
        )
        self.controller.render()

    def _show_backup_cancelled(self, message: str) -> None:
        if self._session:
            self._session_store.finish(self._session, status="cancelled", error=message)
            self._session = None
        self.controller.state = replace(
            self.controller.state,
            phase=AppPhase.BACKUP_CANCELLED,
            error=None,
            current_file=None,
            menu_index=0,
        )
        self.controller.render()

    def _source_still_present(self) -> bool:
        if self._source_device is None:
            return False
        return any(str(item.device) == self._source_device for item in self.detector.detect())

    def _power_off(self) -> None:
        self.controller.state = replace(
            self.controller.state,
            phase=AppPhase.SHUTTING_DOWN,
            message="Please wait...",
            menu_index=0,
        )
        self.controller.render()
        try:
            self.mounter.unmount()
        except SourceMountError:
            LOG.exception("Source unmount before shutdown failed")
        self.power.power_off()

    def _eject_media(self) -> None:
        self.controller.state = replace(
            self.controller.state,
            phase=AppPhase.EJECTING,
            message="Unmounting...",
            error=None,
        )
        self.controller.render()
        try:
            self.mounter.unmount()
        except SourceMountError as exc:
            LOG.exception("Unable to eject source media")
            self.controller.state = replace(
                self.controller.state,
                phase=AppPhase.ERROR,
                message="Eject failed",
                error=str(exc),
            )
        else:
            self.controller.state = replace(
                self.controller.state,
                phase=AppPhase.SAFE_TO_REMOVE,
                message="Safe to remove SD",
                files_total=0,
                bytes_total=0,
                menu_index=0,
            )
        self.controller.render()
