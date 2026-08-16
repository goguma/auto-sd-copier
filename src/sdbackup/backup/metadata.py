from __future__ import annotations

from datetime import datetime
from pathlib import Path

import exifread


EXIF_DATE_KEYS = (
    "EXIF DateTimeOriginal",
    "EXIF DateTimeDigitized",
    "Image DateTime",
)


def capture_datetime(path: Path) -> datetime:
    try:
        with path.open("rb") as stream:
            tags = exifread.process_file(stream, details=False, stop_tag="DateTimeOriginal")
        for key in EXIF_DATE_KEYS:
            value = tags.get(key)
            if value:
                try:
                    return datetime.strptime(str(value), "%Y:%m:%d %H:%M:%S")
                except ValueError:
                    continue
    except (OSError, ValueError):
        pass
    return datetime.fromtimestamp(path.stat().st_mtime)
