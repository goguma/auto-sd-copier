from __future__ import annotations

from datetime import datetime
from pathlib import Path


def destination_for(
    root: Path,
    manufacturer: str,
    captured_at: datetime,
    filename: str,
) -> Path:
    safe_manufacturer = manufacturer if manufacturer else "Unknown"
    return (
        root
        / safe_manufacturer
        / captured_at.strftime("%Y")
        / captured_at.strftime("%Y-%m-%d")
        / filename
    )
