"""Shared data shapes for the context artifact: ContextItem, Manifest, BuildResult."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Literal

Kind = Literal["highlight", "note"]


@dataclass(frozen=True)
class ContextItem:
    id: str
    source_id: str
    source_checksum: str
    kind: Kind
    text: str
    book_id: str
    title: str
    authors: list[str]
    loc_start: int
    loc_end: int
    added_at: datetime | None
    merged_source_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["added_at"] = self.added_at.isoformat() if self.added_at else None
        return d


@dataclass
class Manifest:
    artifact_version: str
    schema_version: str
    build_timestamp: str
    source_filename: str
    source_checksum: str
    counts_by_kind: dict[str, int]
    added_count: int
    changed_count: int
    deleted_count: int
    merged_count: int
    rejected_count: int
    warnings: list[str]
    embedding_model: str
    embedding_revision: str
    retrieval_config_version: str
    file_checksums: dict[str, str]
    privacy_classification: str = "private"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class BuildResult:
    manifest: Manifest
    items: list[ContextItem]
    artifact_dir: str
