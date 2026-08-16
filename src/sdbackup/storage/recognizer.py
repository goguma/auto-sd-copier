from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import exifread


@dataclass(frozen=True, slots=True)
class DeviceMatch:
    manufacturer: str
    confidence: int
    reasons: tuple[str, ...]


RULES: dict[str, dict[str, frozenset[str]]] = {
    "Canon": {
        "extensions": frozenset({".cr2", ".cr3"}),
        "tokens": frozenset({"canon", "eos"}),
    },
    "Sony": {
        "extensions": frozenset({".arw"}),
        "tokens": frozenset({"sony", "msdcf", "private/m4root"}),
    },
    "Pentax": {
        "extensions": frozenset({".pef"}),
        "tokens": frozenset({"pentax", "pentx", "imgp"}),
    },
    "Olympus": {
        "extensions": frozenset({".orf"}),
        "tokens": frozenset({"olymp", "olympus"}),
    },
    "Samsung": {
        "extensions": frozenset({".srw"}),
        "tokens": frozenset({"samsung"}),
    },
    "Nikon": {
        "extensions": frozenset({".nef", ".nrw"}),
        "tokens": frozenset({"nikon"}),
    },
    "Fujifilm": {
        "extensions": frozenset({".raf"}),
        "tokens": frozenset({"fuji", "fujifilm"}),
    },
    "Panasonic": {
        "extensions": frozenset({".rw2"}),
        "tokens": frozenset({"panasonic"}),
    },
}


def recognize_device(root: Path, files: tuple[Path, ...], label: str | None = None) -> DeviceMatch:
    relative_names = tuple(path.relative_to(root).as_posix().lower() for path in files)
    extensions = frozenset(path.suffix.lower() for path in files)
    searchable = "\n".join(relative_names[:5000])
    label_text = (label or "").lower()
    exif_make = _sample_exif_make(files)
    scored: list[tuple[int, str, tuple[str, ...]]] = []

    for manufacturer, rule in RULES.items():
        score = 0
        reasons: list[str] = []
        matched_extensions = extensions & rule["extensions"]
        if matched_extensions:
            score += 60
            reasons.append("raw:" + ",".join(sorted(matched_extensions)))
        matched_tokens = tuple(token for token in rule["tokens"] if token in searchable)
        if matched_tokens:
            score += 30
            reasons.append("path:" + ",".join(sorted(matched_tokens)))
        if any(token in label_text for token in rule["tokens"]):
            score += 20
            reasons.append("label")
        if manufacturer.lower() in exif_make or any(
            token in exif_make for token in rule["tokens"]
        ):
            score += 70
            reasons.append("exif-make")
        scored.append((score, manufacturer, tuple(reasons)))

    score, manufacturer, reasons = max(scored, default=(0, "Unknown", ()))
    tied = sum(1 for candidate, _, _ in scored if candidate == score and candidate > 0) > 1
    if score < 30 or tied:
        return DeviceMatch("Unknown", score, reasons)
    return DeviceMatch(manufacturer, min(score, 100), reasons)


def _sample_exif_make(files: tuple[Path, ...]) -> str:
    for path in files:
        if path.name.startswith("._") or path.suffix.lower() not in {".jpg", ".jpeg"}:
            continue
        try:
            with path.open("rb") as stream:
                tags = exifread.process_file(stream, details=False, stop_tag="Make")
            make = tags.get("Image Make")
            if make:
                return str(make).strip().lower()
        except (OSError, ValueError):
            continue
    return ""
