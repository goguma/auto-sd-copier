from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import tomllib


@dataclass(frozen=True, slots=True)
class AppConfig:
    name: str = "SD Backup"
    log_level: str = "INFO"
    health_check_interval_seconds: float = 5.0


@dataclass(frozen=True, slots=True)
class DisplayConfig:
    backend: str = "console"
    preview_path: Path = Path("var/previews/lcd.png")
    width: int = 240
    height: int = 240
    spi_bus: int = 0
    spi_device: int = 0
    spi_speed_hz: int = 40_000_000
    dc_pin: int = 25
    reset_pin: int = 27
    backlight_pin: int = 24
    rotation: int = 0


@dataclass(frozen=True, slots=True)
class ButtonsConfig:
    enabled: bool = True
    debounce_milliseconds: int = 50
    rotation: int = 0
    invert_up_down: bool = False
    invert_left_right: bool = False
    up_pin: int = 6
    down_pin: int = 19
    left_pin: int = 5
    right_pin: int = 26
    press_pin: int = 13
    key1_pin: int = 21
    key2_pin: int = 20
    key3_pin: int = 16

    @property
    def pins(self) -> dict[str, int]:
        return {
            "up": self.up_pin,
            "down": self.down_pin,
            "left": self.left_pin,
            "right": self.right_pin,
            "press": self.press_pin,
            "key1": self.key1_pin,
            "key2": self.key2_pin,
            "key3": self.key3_pin,
        }


@dataclass(frozen=True, slots=True)
class DestinationConfig:
    path: Path = Path("/mnt/nas/Photo")
    mount_point: Path = Path("/mnt/nas")
    expected_source: str = ""
    allowed_filesystems: tuple[str, ...] = ("nfs", "nfs4")
    write_probe: bool = True


@dataclass(frozen=True, slots=True)
class SourceConfig:
    mount_point: Path = Path("/run/sdbackup/source")
    read_only: bool = True


@dataclass(frozen=True, slots=True)
class BackupConfig:
    verification: str = "sha256"
    chunk_size_mib: int = 8
    session_directory: Path = Path("/var/lib/sdbackup/sessions")
    stall_timeout_seconds: float = 30.0
    auto_resume: bool = True


@dataclass(frozen=True, slots=True)
class Config:
    app: AppConfig
    display: DisplayConfig
    buttons: ButtonsConfig
    destination: DestinationConfig
    source: SourceConfig
    backup: BackupConfig


def load_config(path: Path) -> Config:
    with path.open("rb") as stream:
        raw = tomllib.load(stream)

    app = raw.get("app", {})
    display = raw.get("display", {})
    buttons = raw.get("buttons", {})
    destination = raw.get("destination", {})
    source = raw.get("source", {})
    backup = raw.get("backup", {})

    return Config(
        app=AppConfig(
            name=str(app.get("name", "SD Backup")),
            log_level=str(app.get("log_level", "INFO")),
            health_check_interval_seconds=float(
                app.get("health_check_interval_seconds", 5.0)
            ),
        ),
        display=DisplayConfig(
            backend=str(display.get("backend", "console")),
            preview_path=Path(display.get("preview_path", "var/previews/lcd.png")),
            width=int(display.get("width", 240)),
            height=int(display.get("height", 240)),
            spi_bus=int(display.get("spi_bus", 0)),
            spi_device=int(display.get("spi_device", 0)),
            spi_speed_hz=int(display.get("spi_speed_hz", 40_000_000)),
            dc_pin=int(display.get("dc_pin", 25)),
            reset_pin=int(display.get("reset_pin", 27)),
            backlight_pin=int(display.get("backlight_pin", 24)),
            rotation=int(display.get("rotation", 0)),
        ),
        buttons=ButtonsConfig(
            enabled=bool(buttons.get("enabled", True)),
            debounce_milliseconds=int(buttons.get("debounce_milliseconds", 50)),
            rotation=int(buttons.get("rotation", 0)),
            invert_up_down=bool(buttons.get("invert_up_down", False)),
            invert_left_right=bool(buttons.get("invert_left_right", False)),
            up_pin=int(buttons.get("up_pin", 6)),
            down_pin=int(buttons.get("down_pin", 19)),
            left_pin=int(buttons.get("left_pin", 5)),
            right_pin=int(buttons.get("right_pin", 26)),
            press_pin=int(buttons.get("press_pin", 13)),
            key1_pin=int(buttons.get("key1_pin", 21)),
            key2_pin=int(buttons.get("key2_pin", 20)),
            key3_pin=int(buttons.get("key3_pin", 16)),
        ),
        destination=DestinationConfig(
            path=Path(destination.get("path", "/mnt/nas/Photo")),
            mount_point=Path(destination.get("mount_point", "/mnt/nas")),
            expected_source=str(destination.get("expected_source", "")),
            allowed_filesystems=tuple(
                str(item)
                for item in destination.get("allowed_filesystems", ["nfs", "nfs4"])
            ),
            write_probe=bool(destination.get("write_probe", True)),
        ),
        source=SourceConfig(
            mount_point=Path(source.get("mount_point", "/run/sdbackup/source")),
            read_only=bool(source.get("read_only", True)),
        ),
        backup=BackupConfig(
            verification=str(backup.get("verification", "sha256")),
            chunk_size_mib=int(backup.get("chunk_size_mib", 8)),
            session_directory=Path(
                backup.get("session_directory", "/var/lib/sdbackup/sessions")
            ),
            stall_timeout_seconds=float(backup.get("stall_timeout_seconds", 30.0)),
            auto_resume=bool(backup.get("auto_resume", True)),
        ),
    )
