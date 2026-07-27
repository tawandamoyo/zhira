"""Canonicalize raw records into ContextItems: book identity, source/content
identity, and merging of overlapping highlights (docs/PLAN.md §5.1, §9).
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from marginalia.ingest.parse import RawRecord
from marginalia.models import ContextItem

_WHITESPACE_RE = re.compile(r"\s+")
_PUNCT_RE = re.compile(r"[.,;:]")


def normalize_title(title: str) -> str:
    return _WHITESPACE_RE.sub(" ", _PUNCT_RE.sub("", title)).strip()


def normalize_author(author: str) -> str:
    return _WHITESPACE_RE.sub(" ", author.strip())


def _hash(*parts: str) -> str:
    h = hashlib.sha256()
    for p in parts:
        h.update(p.encode("utf-8"))
        h.update(b"\x00")
    return h.hexdigest()[:32]


def derive_book_id(title: str, authors: list[str]) -> str:
    normalized_authors = sorted(normalize_author(a) for a in authors)
    return _hash(normalize_title(title), *normalized_authors)


def _derive_source_id(book_id: str, kind: str, loc_start: int, loc_end: int) -> str:
    """Identity of this book/kind/location slot, independent of content."""
    return _hash(book_id, kind, str(loc_start), str(loc_end))


def _derive_id(source_id: str, checksum: str) -> str:
    """Identity of this exact content at this slot; changes when text edits."""
    return _hash(source_id, checksum)


@dataclass
class _Cluster:
    primary: RawRecord
    primary_source_id: str
    merged_source_ids: list[str]


def _overlaps(a: RawRecord, b: RawRecord) -> bool:
    return a.loc_start <= b.loc_end and b.loc_start <= a.loc_end


def canonicalize(records: list[RawRecord]) -> tuple[list[ContextItem], list[str], int]:
    """Canonicalize and merge overlapping highlights within the same book/kind.

    Returns (items, warnings, rejected_count). A record is merged into another
    when their locations overlap and one's text is a substring of the other's;
    the superset text wins and the other's source id is recorded in
    merged_source_ids.

    Two records at the exact same book/kind/location whose texts are neither
    substrings of one another have no upstream property that can distinguish
    them stably across rebuilds (Kindle exports carry no per-record id).
    Assigning either of them an arbitrary suffix would make identity depend on
    input order, producing false "changed"/"deleted" classifications on
    reorder. Rather than fabricate an unstable identity, every record sharing
    such a slot is excluded from the artifact and reported as rejected.
    """
    warnings: list[str] = []
    rejected = 0
    groups: dict[tuple[str, str], list[_Cluster]] = {}
    unresolvable: dict[tuple[str, str], set[str]] = {}

    for record in records:
        book_id = derive_book_id(record.book_title, record.authors)
        source_id = _derive_source_id(book_id, record.kind, record.loc_start, record.loc_end)
        key = (book_id, record.kind)
        clusters = groups.setdefault(key, [])
        unresolvable_ids = unresolvable.setdefault(key, set())

        if source_id in unresolvable_ids:
            warnings.append(
                f"record rejected: unresolvable source id collision for book_id={book_id} "
                f"kind={record.kind} loc={record.loc_start}-{record.loc_end}"
            )
            rejected += 1
            continue

        merged = False
        for cluster in clusters:
            if not _overlaps(cluster.primary, record):
                continue
            if record.text in cluster.primary.text:
                cluster.merged_source_ids.append(source_id)
                merged = True
                break
            if cluster.primary.text in record.text:
                cluster.merged_source_ids.append(cluster.primary_source_id)
                cluster.primary = record
                cluster.primary_source_id = source_id
                merged = True
                break

        if not merged:
            colliding = next((c for c in clusters if c.primary_source_id == source_id), None)
            if colliding is not None:
                clusters.remove(colliding)
                unresolvable_ids.add(source_id)
                warnings.append(
                    f"record rejected: source id collision for book_id={book_id} kind={record.kind} "
                    f"loc={record.loc_start}-{record.loc_end} has no stable upstream identity; "
                    f"excluding all conflicting records"
                )
                rejected += 2 + len(colliding.merged_source_ids)
                continue
            clusters.append(_Cluster(primary=record, primary_source_id=source_id, merged_source_ids=[]))

    items: list[ContextItem] = []
    for (book_id, _kind), clusters in groups.items():
        for cluster in clusters:
            record = cluster.primary
            item_id = _derive_id(cluster.primary_source_id, record.checksum)
            if cluster.merged_source_ids:
                warnings.append(
                    f"merged {len(cluster.merged_source_ids)} overlapping record(s) "
                    f"into book_id={book_id} loc={record.loc_start}-{record.loc_end}"
                )
            items.append(
                ContextItem(
                    id=item_id,
                    source_id=cluster.primary_source_id,
                    source_checksum=record.checksum,
                    kind=record.kind,
                    text=record.text,
                    book_id=book_id,
                    title=record.book_title,
                    authors=record.authors,
                    loc_start=record.loc_start,
                    loc_end=record.loc_end,
                    added_at=record.added_at,
                    merged_source_ids=cluster.merged_source_ids,
                )
            )

    return items, warnings, rejected
