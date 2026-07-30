"""Orchestrate parse -> validate -> canonicalize -> merge -> index -> atomic
promote into a versioned context artifact (docs/PLAN.md §5.2, §9).

The promoted artifact is a `current` symlink pointing at a timestamped build
directory under `builds/`. Promotion is a single atomic symlink swap, so a
build that fails at any point before promotion never touches the artifact
readers see.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from marginalia.ingest.canonicalize import canonicalize
from marginalia.ingest.parse import parse_corpus
from marginalia.models import BuildResult, ContextItem, Manifest
from marginalia.retrieval.embeddings import (
    Embedder,
    SentenceTransformerEmbedder,
    build_embeddings,
    load_embeddings,
    save_embeddings,
)
from marginalia.retrieval.fts import build_fts_index

ARTIFACT_VERSION = "1"
SCHEMA_VERSION = "1"
RETRIEVAL_CONFIG_VERSION = "1"

_WORD_RE = re.compile(r"[A-Za-z]{4,}")


def build_artifact(
    corpus_path: Path,
    prior_artifact_dir: Path | None,
    output_root: Path,
    embedder: Embedder | None = None,
) -> BuildResult:
    corpus_path = Path(corpus_path)
    output_root = Path(output_root)
    embedder = embedder or SentenceTransformerEmbedder()

    parsed = parse_corpus(corpus_path)
    items, merge_warnings, canon_rejected = canonicalize(parsed.records)
    warnings = parsed.warnings + merge_warnings
    rejected_count = parsed.rejected_count + canon_rejected

    prior_items = _load_prior_items(prior_artifact_dir)
    added, changed, unchanged, deleted = _classify(items, prior_items)
    absorbed = sum(len(item.merged_source_ids) for item in items)

    prior_manifest = _load_prior_manifest(prior_artifact_dir)
    warnings = warnings + _version_change_warnings(prior_manifest, embedder)

    build_id = f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}"
    build_dir = output_root / "builds" / build_id
    build_dir.mkdir(parents=True, exist_ok=False)

    try:
        _write_items(items, build_dir)
        build_fts_index(items, build_dir / "index.db")
        matrix, item_ids = build_embeddings(items, embedder)
        save_embeddings(matrix, item_ids, build_dir)

        source_checksum = hashlib.sha256(corpus_path.read_bytes()).hexdigest()
        file_checksums = {
            name: hashlib.sha256((build_dir / name).read_bytes()).hexdigest()
            for name in ("items.jsonl", "index.db", "embeddings.npy", "item_ids.json")
        }

        manifest = Manifest(
            artifact_version=ARTIFACT_VERSION,
            schema_version=SCHEMA_VERSION,
            build_timestamp=datetime.now(timezone.utc).isoformat(),
            source_filename=corpus_path.name,
            source_checksum=source_checksum,
            counts_by_kind=_counts_by_kind(items),
            added_count=added,
            changed_count=changed,
            deleted_count=deleted,
            merged_count=absorbed,
            rejected_count=rejected_count,
            warnings=warnings,
            embedding_model=embedder.model_name,
            embedding_revision=embedder.model_revision,
            retrieval_config_version=RETRIEVAL_CONFIG_VERSION,
            file_checksums=file_checksums,
        )
        _validate_build(build_dir, manifest, items, absorbed, parsed.total_count)
        (build_dir / "manifest.json").write_text(json.dumps(manifest.to_dict(), indent=2))
    except BaseException:
        _rmtree(build_dir)
        raise

    artifact_dir = _promote(output_root, build_dir)
    return BuildResult(manifest=manifest, items=items, artifact_dir=str(artifact_dir))


def _counts_by_kind(items: list[ContextItem]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in items:
        counts[item.kind] = counts.get(item.kind, 0) + 1
    return counts


def _write_items(items: list[ContextItem], build_dir: Path) -> None:
    with (build_dir / "items.jsonl").open("w") as f:
        for item in items:
            f.write(json.dumps(item.to_dict()) + "\n")


def _load_prior_items(prior_artifact_dir: Path | None) -> list[ContextItem]:
    if prior_artifact_dir is None:
        return []
    items_path = Path(prior_artifact_dir) / "items.jsonl"
    if not items_path.exists():
        return []
    items = []
    for line in items_path.read_text().splitlines():
        d = json.loads(line)
        d["added_at"] = datetime.fromisoformat(d["added_at"]) if d["added_at"] else None
        items.append(ContextItem(**d))
    return items


def _load_prior_manifest(prior_artifact_dir: Path | None) -> Manifest | None:
    if prior_artifact_dir is None:
        return None
    manifest_path = Path(prior_artifact_dir) / "manifest.json"
    if not manifest_path.exists():
        return None
    return Manifest(**json.loads(manifest_path.read_text()))


def _version_change_warnings(prior_manifest: Manifest | None, embedder: Embedder) -> list[str]:
    """Flag config-driven full rebuilds (schema/canonicalization or embedding
    model changes) so the manifest never reads as a silent no-op sync when the
    representation itself changed underneath unchanged content. A
    canonicalization rule change is expected to bump SCHEMA_VERSION, so both
    share this one signal.
    """
    if prior_manifest is None:
        return []

    warnings = []
    if prior_manifest.schema_version != SCHEMA_VERSION:
        warnings.append(
            "full rebuild: schema_version changed from "
            f"{prior_manifest.schema_version!r} to {SCHEMA_VERSION!r}"
        )
    if (
        prior_manifest.embedding_model != embedder.model_name
        or prior_manifest.embedding_revision != embedder.model_revision
    ):
        warnings.append(
            "full rebuild: embedding model changed from "
            f"{prior_manifest.embedding_model!r}@{prior_manifest.embedding_revision!r} to "
            f"{embedder.model_name!r}@{embedder.model_revision!r}"
        )
    return warnings


def _classify(
    new_items: list[ContextItem], prior_items: list[ContextItem]
) -> tuple[int, int, int, int]:
    prior_by_source = {item.source_id: item for item in prior_items}
    new_by_source = {item.source_id: item for item in new_items}

    added = changed = unchanged = 0
    for source_id, item in new_by_source.items():
        prior_item = prior_by_source.get(source_id)
        if prior_item is None:
            added += 1
        elif prior_item.source_checksum == item.source_checksum:
            unchanged += 1
        else:
            changed += 1

    deleted = sum(1 for source_id in prior_by_source if source_id not in new_by_source)
    return added, changed, unchanged, deleted


def _validate_build(
    build_dir: Path, manifest: Manifest, items: list[ContextItem], absorbed_count: int, raw_total: int
) -> None:
    item_count = len(items)
    expected_total = manifest.rejected_count + item_count + absorbed_count
    if expected_total != raw_total:
        raise ValueError(
            f"count reconciliation failed: rejected({manifest.rejected_count}) + "
            f"items({item_count}) + absorbed({absorbed_count}) = {expected_total} != raw({raw_total})"
        )

    for name in ("items.jsonl", "index.db", "embeddings.npy", "item_ids.json"):
        path = build_dir / name
        if not path.exists():
            raise ValueError(f"build validation failed: missing {name}")
        actual_checksum = hashlib.sha256(path.read_bytes()).hexdigest()
        expected_checksum = manifest.file_checksums[name]
        if actual_checksum != expected_checksum:
            raise ValueError(
                f"build validation failed: checksum mismatch for {name} "
                f"(expected {expected_checksum}, got {actual_checksum})"
            )

    _validate_items_jsonl(build_dir, items)
    _validate_sqlite_index(build_dir / "index.db", item_count)
    _validate_fts_index(build_dir / "index.db", items)
    _validate_embeddings(build_dir, items)


def _validate_items_jsonl(build_dir: Path, items: list[ContextItem]) -> None:
    lines = (build_dir / "items.jsonl").read_text().splitlines()
    if len(lines) != len(items):
        raise ValueError(
            f"build validation failed: items.jsonl has {len(lines)} record(s), expected {len(items)}"
        )
    for i, (line, item) in enumerate(zip(lines, items)):
        written = json.loads(line)
        expected = item.to_dict()
        if written != expected:
            raise ValueError(
                f"build validation failed: items.jsonl record {i} (id={item.id}) "
                f"does not match the built item"
            )


def _validate_sqlite_index(db_path: Path, item_count: int) -> None:
    try:
        conn = sqlite3.connect(db_path)
        try:
            (integrity,) = conn.execute("PRAGMA integrity_check").fetchone()
            if integrity != "ok":
                raise ValueError(f"build validation failed: index.db integrity check failed: {integrity}")
            (row_count,) = conn.execute("SELECT COUNT(*) FROM items").fetchone()
            if row_count != item_count:
                raise ValueError(
                    f"build validation failed: index.db has {row_count} row(s), expected {item_count}"
                )
        finally:
            conn.close()
    except sqlite3.DatabaseError as e:
        raise ValueError(f"build validation failed: index.db is not a valid SQLite database: {e}") from e


def _validate_fts_index(db_path: Path, items: list[ContextItem]) -> None:
    conn = sqlite3.connect(db_path)
    try:
        table_exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='items_fts'"
        ).fetchone()
        if not table_exists:
            raise ValueError("build validation failed: items_fts table is missing")

        (fts_count,) = conn.execute("SELECT COUNT(*) FROM items_fts").fetchone()
        if fts_count != len(items):
            raise ValueError(
                f"build validation failed: items_fts has {fts_count} row(s), expected {len(items)}"
            )

        probe = next((item for item in items if _WORD_RE.search(item.text)), None)
        if probe is not None:
            match = _WORD_RE.search(probe.text)
            assert match is not None
            word = match.group(0)
            matched_ids = {
                row[0]
                for row in conn.execute(
                    "SELECT items.id FROM items_fts "
                    "JOIN items ON items.rowid = items_fts.rowid "
                    "WHERE items_fts MATCH ?",
                    (word,),
                )
            }
            if probe.id not in matched_ids:
                raise ValueError(
                    f"build validation failed: FTS MATCH query for {word!r} did not return item {probe.id}"
                )
    finally:
        conn.close()


def _validate_embeddings(build_dir: Path, items: list[ContextItem]) -> None:
    matrix, item_ids = load_embeddings(build_dir)
    expected_ids = [item.id for item in items]
    if item_ids != expected_ids:
        raise ValueError("build validation failed: item_ids.json does not match items.jsonl id order")
    if matrix.shape[0] != len(expected_ids):
        raise ValueError(
            f"build validation failed: embeddings.npy has {matrix.shape[0]} row(s), "
            f"expected {len(expected_ids)}"
        )


def _promote(output_root: Path, build_dir: Path) -> Path:
    output_root.mkdir(parents=True, exist_ok=True)
    current_link = output_root / "current"
    tmp_link = output_root / f".current.tmp.{os.getpid()}.{int(time.time() * 1000)}"
    if tmp_link.exists() or tmp_link.is_symlink():
        tmp_link.unlink()
    os.symlink(build_dir.resolve(), tmp_link)
    os.replace(tmp_link, current_link)
    return current_link


def _rmtree(path: Path) -> None:
    import shutil

    if path.exists():
        shutil.rmtree(path)
