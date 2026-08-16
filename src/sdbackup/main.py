from __future__ import annotations

import argparse
import logging
from pathlib import Path
import sys

from sdbackup.config import Config, load_config
from sdbackup.controller import AppController
from sdbackup.hardware.display import ConsoleDisplay, Display, PngDisplay, St7789Display
from sdbackup.hardware.gpio import GpiodOutputs
from sdbackup.hardware.st7789 import St7789
from sdbackup.system.nas import NasHealthChecker
from sdbackup.runtime import ApplianceRuntime


def build_display(config: Config) -> Display:
    if config.display.backend == "console":
        return ConsoleDisplay()
    if config.display.backend == "png":
        return PngDisplay(
            config.display.preview_path,
            width=config.display.width,
            height=config.display.height,
        )
    if config.display.backend == "st7789":
        import spidev

        spi = spidev.SpiDev()
        spi.open(config.display.spi_bus, config.display.spi_device)
        spi.max_speed_hz = config.display.spi_speed_hz
        spi.mode = 0
        gpio = GpiodOutputs(
            (
                config.display.dc_pin,
                config.display.reset_pin,
                config.display.backlight_pin,
            )
        )
        return St7789Display(
            St7789(
                spi,
                gpio,
                dc_pin=config.display.dc_pin,
                reset_pin=config.display.reset_pin,
                backlight_pin=config.display.backlight_pin,
                width=config.display.width,
                height=config.display.height,
                rotation=config.display.rotation,
            )
        )
    raise ValueError(f"Unsupported display backend: {config.display.backend}")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="SD to NAS backup appliance")
    parser.add_argument(
        "--config", type=Path, default=Path("config/config.toml"), help="TOML config"
    )
    parser.add_argument(
        "--console", action="store_true", help="override display backend with console"
    )
    parser.add_argument(
        "--once", action="store_true", help="initialize once instead of running as a daemon"
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    config = load_config(args.config)
    logging.basicConfig(
        level=getattr(logging, config.app.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    display = ConsoleDisplay() if args.console else build_display(config)
    controller = AppController(display, NasHealthChecker(config.destination))
    if args.once:
        state = controller.initialize()
        return 0 if state.nas_connected else 1
    ApplianceRuntime(config, controller).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
