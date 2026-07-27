"""Parse and validate raw Kindle export records against the input schema (docs/PLAN.md §2)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

_LOCATION_RE = re.compile(r"^(\d+)-(\d+)$")
_VALID_TYPES = {"Highlight": "highlight", "Note": "note"}
_REQUIRED_FIELDS = ("bookTitle", "authors", "type", "location", "text", "checksum")


@dataclass(frozen=True)
class RawRecord:
    book_title: str
    authors: list[str]
    kind: str
    loc_start: int
    loc_end: int
    text: str
    checksum: str
    added_at: datetime | None


@dataclass
class ParseResult:
    records: list[RawRecord]
    warnings: list[str]
    rejected_count: int
    total_count: int


def parse_corpus(corpus_path: Path) -> ParseResult:
    raw = json.loads(Path(corpus_path).read_text())
    if not isinstance(raw, list):
        raise ValueError(f"{corpus_path}: expected a JSON array of records")

    records: list[RawRecord] = []
    warnings: list[str] = []
    rejected = 0

    for i, entry in enumerate(raw):
        record, error, soft_warning = _validate_record(entry, i)
        if error or record is None:
            warnings.append(error or f"record {i}: rejected")
            rejected += 1
            continue
        if soft_warning:
            warnings.append(soft_warning)
        records.append(record)

    return ParseResult(records=records, warnings=warnings, rejected_count=rejected, total_count=len(raw))


def _validate_record(entry: dict, index: int) -> tuple[RawRecord | None, str | None, str | None]:
    if not isinstance(entry, dict):
        return None, f"record {index}: not a JSON object", None

    missing = [f for f in _REQUIRED_FIELDS if f not in entry]
    if missing:
        return None, f"record {index}: missing required field(s) {missing}", None

    if not isinstance(entry["bookTitle"], str) or not entry["bookTitle"]:
        return None, f"record {index}: bookTitle must be a non-empty string", None

    if not isinstance(entry["type"], str):
        return None, f"record {index}: type must be a string", None
    kind = _VALID_TYPES.get(entry["type"])
    if kind is None:
        return None, f"record {index}: unknown type {entry['type']!r}", None

    if not isinstance(entry["authors"], list) or not entry["authors"]:
        return None, f"record {index}: authors must be a non-empty list", None
    if not all(isinstance(a, str) and a for a in entry["authors"]):
        return None, f"record {index}: authors must all be non-empty strings", None

    if not isinstance(entry["location"], str):
        return None, f"record {index}: location must be a string", None
    loc_match = _LOCATION_RE.match(entry["location"])
    if not loc_match:
        return None, f"record {index}: malformed location {entry['location']!r}", None
    loc_start, loc_end = int(loc_match.group(1)), int(loc_match.group(2))

    if not isinstance(entry["text"], str) or not entry["text"]:
        return None, f"record {index}: empty text", None

    if not isinstance(entry["checksum"], str) or not entry["checksum"]:
        return None, f"record {index}: checksum must be a non-empty string", None

    added_at = None
    soft_warnings = []
    raw_added = entry.get("dateAdded")
    if raw_added:
        if not isinstance(raw_added, str):
            return None, f"record {index}: malformed dateAdded {raw_added!r}", None
        try:
            added_at = datetime.fromisoformat(raw_added.replace("Z", "+00:00")).astimezone(
                timezone.utc
            )
        except ValueError:
            return None, f"record {index}: malformed dateAdded {raw_added!r}", None
    else:
        soft_warnings.append(f"record {index}: missing dateAdded")

    extra = set(entry) - set(_REQUIRED_FIELDS) - {"dateAdded"}
    if extra:
        soft_warnings.append(f"record {index}: unexpected field(s) {sorted(extra)}")

    soft_warning = "; ".join(soft_warnings) or None

    record = RawRecord(
        book_title=entry["bookTitle"],
        authors=list(entry["authors"]),
        kind=kind,
        loc_start=loc_start,
        loc_end=loc_end,
        text=entry["text"],
        checksum=entry["checksum"],
        added_at=added_at,
    )
    return record, None, soft_warning
