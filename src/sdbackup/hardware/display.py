from __future__ import annotations

from pathlib import Path
from typing import Protocol

from PIL import Image, ImageDraw, ImageFont

from sdbackup.ui.view import ViewModel


class Display(Protocol):
    def show(self, view: ViewModel) -> None: ...


class ConsoleDisplay:
    def show(self, view: ViewModel) -> None:
        details = f" | error={view.error}" if view.error else ""
        print(f"[{view.phase.value}] {view.title}: {view.message} | {view.status}{details}")


class MemoryDisplay:
    """Test double that retains the last rendered view."""

    def __init__(self) -> None:
        self.last_view: ViewModel | None = None
        self.history: list[ViewModel] = []

    def show(self, view: ViewModel) -> None:
        self.last_view = view
        self.history.append(view)


class PngDisplay:
    """Render the future 240x240 LCD output to a PNG while hardware is absent."""

    def __init__(self, output: Path, *, width: int = 240, height: int = 240) -> None:
        self.output = output
        self.width = width
        self.height = height

    def show(self, view: ViewModel) -> None:
        image = render_view(view, width=self.width, height=self.height)
        self.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.output.with_suffix(self.output.suffix + ".tmp")
        image.save(temporary, format="PNG")
        temporary.replace(self.output)


def render_view(view: ViewModel, *, width: int = 240, height: int = 240) -> Image.Image:
    image = Image.new("RGB", (width, height), "black")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=16)
    title_font = ImageFont.load_default(size=24)

    draw.text((16, 20), view.title, fill="#FFFFFF", font=title_font)
    draw.line((16, 58, width - 16, 58), fill="#404040", width=1)
    if view.menu_items:
        info_font = ImageFont.load_default(size=15)
        draw.multiline_text(
            (16, 68), view.message, fill="#E8E8E8", font=info_font, spacing=3
        )
        menu_font = ImageFont.load_default(size=18)
        menu_y = 105 if len(view.menu_items) == 3 else 122
        for index, item in enumerate(view.menu_items):
            prefix = ">" if index == view.menu_index else " "
            color = "#5CE17A" if index == view.menu_index else "#D0D0D0"
            draw.text((16, menu_y), f"{prefix} {item}", fill=color, font=menu_font)
            menu_y += 29
    else:
        draw.multiline_text(
            (16, 78), view.message, fill="#E8E8E8", font=font, spacing=5
        )
        if view.progress is not None:
            progress = min(1.0, max(0.0, view.progress))
            draw.rectangle((16, 175, width - 16, 193), outline="#707070")
            draw.rectangle((18, 177, 18 + int((width - 36) * progress), 191), fill="#5CE17A")
    status_color = "#5CE17A" if "Connected" in view.status else "#FFCC4D"
    if view.back_hint:
        hint_font = ImageFont.load_default(size=14)
        draw.text((16, height - 40), "< Back", fill="#8EC8FF", font=hint_font)
    # A screen with a back hint needs the bottom row for the NAS status even
    # when it has no selectable menu (for example, the Details screen).
    status_y = height - 20 if view.menu_items or view.back_hint else height - 42
    status_font = ImageFont.load_default(size=13 if view.menu_items else 16)
    draw.text((16, status_y), view.status, fill=status_color, font=status_font)
    # Menu screens already present the failure reason as their message. Drawing
    # it a second time would overlap the action rows.
    if view.error and not view.menu_items:
        draw.multiline_text(
            (16, 128), view.error, fill="#FF6868", font=font, spacing=4
        )

    return image


class St7789Display:
    def __init__(self, driver: "St7789") -> None:
        self.driver = driver
        self.driver.initialize()

    def show(self, view: ViewModel) -> None:
        self.driver.display(
            render_view(view, width=self.driver.width, height=self.driver.height)
        )

    def close(self) -> None:
        self.driver.close()


from sdbackup.hardware.st7789 import St7789  # noqa: E402
