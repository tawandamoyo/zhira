from __future__ import annotations

import json
from pathlib import Path

import pytest

from marginalia.ingest.build import build_artifact


def test_fresh_build_writes_manifest_with_all_required_fields(tmp_path, sample_corpus_path, fake_embedder):
    output_root = tmp_path / "artifact"
    result = build_artifact(sample_corpus_path, prior_artifact_dir=None, output_root=output_root, embedder=fake_embedder)

    m = result.manifest
    assert m.artifact_version
    assert m.schema_version
    assert m.build_timestamp
    assert m.source_filename == sample_corpus_path.name
    assert str(sample_corpus_path.parent) not in m.source_filename
    assert m.source_checksum
    assert m.counts_by_kind == {"highlight": 5, "note": 1}
    assert m.added_count == 6
    assert m.changed_count == 0
    assert m.deleted_count == 0
    assert m.merged_count == 1
    assert m.rejected_count == 0
    assert m.embedding_model == fake_embedder.model_name
    assert m.embedding_revision == fake_embedder.model_revision
    assert m.retrieval_config_version
    assert set(m.file_checksums) == {"items.jsonl", "index.db", "embeddings.npy", "item_ids.json"}
    assert m.privacy_classification == "private"


def test_fresh_build_promotes_current_symlink_with_all_artifact_files(tmp_path, sample_corpus_path, fake_embedder):
    output_root = tmp_path / "artifact"
    result = build_artifact(sample_corpus_path, prior_artifact_dir=None, output_root=output_root, embedder=fake_embedder)

    artifact_dir = Path(result.artifact_dir)
    assert artifact_dir.is_symlink()
    assert (artifact_dir / "manifest.json").exists()
    assert (artifact_dir / "index.db").exists()
    assert (artifact_dir / "embeddings.npy").exists()
    assert (artifact_dir / "item_ids.json").exists()
    assert (artifact_dir / "items.jsonl").exists()


def test_rerun_on_unchanged_input_classifies_everything_unchanged(tmp_path, sample_corpus_path, fake_embedder):
    output_root = tmp_path / "artifact"
    first = build_artifact(sample_corpus_path, prior_artifact_dir=None, output_root=output_root, embedder=fake_embedder)

    second = build_artifact(
        sample_corpus_path,
        prior_artifact_dir=Path(first.artifact_dir),
        output_root=output_root,
        embedder=fake_embedder,
    )

    assert second.manifest.added_count == 0
    assert second.manifest.changed_count == 0
    assert second.manifest.deleted_count == 0
    assert len(second.items) == len(first.items)


def test_editing_a_highlight_is_classified_as_changed_not_added(tmp_path, sample_corpus_path, fake_embedder):
    output_root = tmp_path / "artifact"
    first = build_artifact(sample_corpus_path, prior_artifact_dir=None, output_root=output_root, embedder=fake_embedder)

    corpus = json.loads(sample_corpus_path.read_text())
    corpus[4]["text"] = "War is God's way of teaching us geography (edited)."
    corpus[4]["checksum"] = "aaaa0000000000000000000000000099"
    edited_path = tmp_path / "edited_clippings.json"
    edited_path.write_text(json.dumps(corpus))

    second = build_artifact(
        edited_path, prior_artifact_dir=Path(first.artifact_dir), output_root=output_root, embedder=fake_embedder
    )

    assert second.manifest.changed_count == 1
    assert second.manifest.added_count == 0
    assert second.manifest.deleted_count == 0


def test_deleting_a_highlight_is_classified_as_deleted_and_absent_from_new_items(
    tmp_path, sample_corpus_path, fake_embedder
):
    output_root = tmp_path / "artifact"
    first = build_artifact(sample_corpus_path, prior_artifact_dir=None, output_root=output_root, embedder=fake_embedder)

    corpus = json.loads(sample_corpus_path.read_text())
    del corpus[6]  # Zhuangzi highlight
    reduced_path = tmp_path / "reduced_clippings.json"
    reduced_path.write_text(json.dumps(corpus))

    second = build_artifact(
        reduced_path, prior_artifact_dir=Path(first.artifact_dir), output_root=output_root, embedder=fake_embedder
    )

    assert second.manifest.deleted_count == 1
    assert not any(i.title == "Zhuangzi" for i in second.items)

    import sqlite3

    conn = sqlite3.connect(Path(second.artifact_dir) / "index.db")
    try:
        title_matches = conn.execute("SELECT id FROM items WHERE title = 'Zhuangzi'").fetchall()
        text_matches = conn.execute(
            "SELECT items.id FROM items_fts JOIN items ON items.rowid = items_fts.rowid "
            "WHERE items_fts MATCH 'flow'"
        ).fetchall()
    finally:
        conn.close()
    assert title_matches == []
    assert text_matches == []


def test_rerun_on_unchanged_input_produces_byte_stable_artifact_files(tmp_path, sample_corpus_path, fake_embedder):
    output_root = tmp_path / "artifact"
    first = build_artifact(sample_corpus_path, prior_artifact_dir=None, output_root=output_root, embedder=fake_embedder)

    second = build_artifact(
        sample_corpus_path,
        prior_artifact_dir=Path(first.artifact_dir),
        output_root=output_root,
        embedder=fake_embedder,
    )

    assert second.manifest.file_checksums == first.manifest.file_checksums


def test_adding_a_highlight_is_classified_as_added_and_prior_records_keep_their_status(
    tmp_path, sample_corpus_path, fake_embedder
):
    output_root = tmp_path / "artifact"
    first = build_artifact(sample_corpus_path, prior_artifact_dir=None, output_root=output_root, embedder=fake_embedder)

    corpus = json.loads(sample_corpus_path.read_text())
    corpus.append(
        {
            "bookTitle": "New Book",
            "authors": ["New Author"],
            "type": "Highlight",
            "location": "10-10",
            "dateAdded": "2024-01-01T00:00:00.000Z",
            "text": "A brand new highlight not in the prior artifact.",
            "checksum": "aaaa0000000000000000000000000099",
        }
    )
    extended_path = tmp_path / "extended_clippings.json"
    extended_path.write_text(json.dumps(corpus))

    second = build_artifact(
        extended_path, prior_artifact_dir=Path(first.artifact_dir), output_root=output_root, embedder=fake_embedder
    )

    assert second.manifest.added_count == 1
    assert second.manifest.changed_count == 0
    assert second.manifest.deleted_count == 0
    assert len(second.items) == len(first.items) + 1
    assert any(i.title == "New Book" for i in second.items)


def test_extended_highlight_across_a_sync_is_classified_as_delete_and_add(tmp_path, fake_embedder):
    # An extended/overlapping highlight is only merge-eligible within a single
    # build (canonicalize.py). Once a highlight has already been promoted,
    # extending its location range across a sync produces a new source_id:
    # there is no stable upstream signal to link it back to the prior record,
    # so it is classified as a deletion of the old slot plus an addition of
    # the new one, rather than fabricated as a "change".
    records = [
        {
            "bookTitle": "Extend Book",
            "authors": ["Some Author"],
            "type": "Highlight",
            "location": "500-500",
            "dateAdded": "2022-01-01T00:00:00.000Z",
            "text": "a partial highlight",
            "checksum": "ffff0000000000000000000000000001",
        }
    ]
    corpus_path = tmp_path / "extend.json"
    corpus_path.write_text(json.dumps(records))

    output_root = tmp_path / "artifact"
    first = build_artifact(corpus_path, prior_artifact_dir=None, output_root=output_root, embedder=fake_embedder)
    assert first.manifest.added_count == 1

    extended_records = [
        {
            "bookTitle": "Extend Book",
            "authors": ["Some Author"],
            "type": "Highlight",
            "location": "500-510",
            "dateAdded": "2022-01-01T00:00:00.000Z",
            "text": "a partial highlight extended further",
            "checksum": "ffff0000000000000000000000000002",
        }
    ]
    extended_path = tmp_path / "extend_v2.json"
    extended_path.write_text(json.dumps(extended_records))

    second = build_artifact(
        extended_path, prior_artifact_dir=Path(first.artifact_dir), output_root=output_root, embedder=fake_embedder
    )

    assert second.manifest.added_count == 1
    assert second.manifest.deleted_count == 1
    assert second.manifest.changed_count == 0
    assert len(second.items) == 1
    assert second.items[0].text == "a partial highlight extended further"


def test_schema_version_change_triggers_full_rebuild_warning(tmp_path, sample_corpus_path, fake_embedder, monkeypatch):
    output_root = tmp_path / "artifact"
    first = build_artifact(sample_corpus_path, prior_artifact_dir=None, output_root=output_root, embedder=fake_embedder)

    monkeypatch.setattr("marginalia.ingest.build.SCHEMA_VERSION", "2")

    second = build_artifact(
        sample_corpus_path, prior_artifact_dir=Path(first.artifact_dir), output_root=output_root, embedder=fake_embedder
    )

    assert any("schema_version" in w for w in second.manifest.warnings)


def test_embedding_model_change_triggers_full_rebuild_warning(tmp_path, sample_corpus_path, fake_embedder):
    output_root = tmp_path / "artifact"
    first = build_artifact(sample_corpus_path, prior_artifact_dir=None, output_root=output_root, embedder=fake_embedder)

    class OtherEmbedder:
        model_name = "a-different-model"
        model_revision = "rev-2"

        def encode(self, texts):
            return fake_embedder.encode(texts)

    second = build_artifact(
        sample_corpus_path,
        prior_artifact_dir=Path(first.artifact_dir),
        output_root=output_root,
        embedder=OtherEmbedder(),
    )

    assert any("embedding model" in w for w in second.manifest.warnings)


def test_changed_canonicalization_rule_triggers_full_rebuild_warning_not_fake_changed_counts(
    tmp_path, sample_corpus_path, fake_embedder, monkeypatch
):
    # A canonicalization rule change (e.g. a different id-derivation
    # algorithm) is expected to bump SCHEMA_VERSION, since it changes the
    # meaning of the artifact's identity scheme. Classification counts track
    # content identity (source_checksum), not the derived id, so unchanged
    # source content with a different id-derivation salt still classifies as
    # "unchanged" per record -- the version-mismatch warning is what signals
    # the representation-level rebuild, not a fabricated per-item "changed".
    output_root = tmp_path / "artifact"
    first = build_artifact(sample_corpus_path, prior_artifact_dir=None, output_root=output_root, embedder=fake_embedder)

    import marginalia.ingest.canonicalize as canon_module

    real_derive_id = canon_module._derive_id
    monkeypatch.setattr(canon_module, "_derive_id", lambda source_id, checksum: real_derive_id(source_id, checksum + "-v2"))
    monkeypatch.setattr("marginalia.ingest.build.SCHEMA_VERSION", "2")

    second = build_artifact(
        sample_corpus_path, prior_artifact_dir=Path(first.artifact_dir), output_root=output_root, embedder=fake_embedder
    )

    assert second.manifest.changed_count == 0
    assert second.manifest.added_count == 0
    assert second.manifest.deleted_count == 0
    assert any("schema_version" in w for w in second.manifest.warnings)


def test_deterministic_ids_are_stable_across_reruns_on_unchanged_input(tmp_path, sample_corpus_path, fake_embedder):
    output_root_a = tmp_path / "a"
    output_root_b = tmp_path / "b"
    result_a = build_artifact(sample_corpus_path, prior_artifact_dir=None, output_root=output_root_a, embedder=fake_embedder)
    result_b = build_artifact(sample_corpus_path, prior_artifact_dir=None, output_root=output_root_b, embedder=fake_embedder)

    ids_a = sorted(i.id for i in result_a.items)
    ids_b = sorted(i.id for i in result_b.items)
    assert ids_a == ids_b


def test_corrupted_index_file_fails_validation_and_is_not_promoted(
    tmp_path, sample_corpus_path, fake_embedder, monkeypatch
):
    output_root = tmp_path / "artifact"

    import marginalia.retrieval.fts as fts_module

    real_build_fts_index = fts_module.build_fts_index

    def _corrupting_build_fts_index(items, db_path):
        real_build_fts_index(items, db_path)
        # Truncate the file after it's written so its checksum and integrity
        # no longer match what the manifest will record.
        with open(db_path, "r+b") as f:
            f.truncate(4)

    monkeypatch.setattr("marginalia.ingest.build.build_fts_index", _corrupting_build_fts_index)

    with pytest.raises(ValueError):
        build_artifact(sample_corpus_path, prior_artifact_dir=None, output_root=output_root, embedder=fake_embedder)

    assert not (output_root / "current").exists()


def test_truncated_items_jsonl_fails_validation_and_is_not_promoted(
    tmp_path, sample_corpus_path, fake_embedder, monkeypatch
):
    output_root = tmp_path / "artifact"

    import marginalia.ingest.build as build_module

    real_write_items = build_module._write_items

    def _dropping_write_items(items, build_dir):
        real_write_items(items, build_dir)
        # Drop the last written record so items.jsonl under-reports the build.
        path = build_dir / "items.jsonl"
        lines = path.read_text().splitlines()
        path.write_text("\n".join(lines[:-1]) + "\n")

    monkeypatch.setattr("marginalia.ingest.build._write_items", _dropping_write_items)

    with pytest.raises(ValueError):
        build_artifact(sample_corpus_path, prior_artifact_dir=None, output_root=output_root, embedder=fake_embedder)

    assert not (output_root / "current").exists()


def test_dropped_fts_table_fails_validation_and_is_not_promoted(
    tmp_path, sample_corpus_path, fake_embedder, monkeypatch
):
    output_root = tmp_path / "artifact"

    import sqlite3

    import marginalia.retrieval.fts as fts_module

    real_build_fts_index = fts_module.build_fts_index

    def _dropping_build_fts_index(items, db_path):
        real_build_fts_index(items, db_path)
        conn = sqlite3.connect(db_path)
        try:
            conn.execute("DROP TABLE items_fts")
            conn.commit()
        finally:
            conn.close()

    monkeypatch.setattr("marginalia.ingest.build.build_fts_index", _dropping_build_fts_index)

    with pytest.raises(ValueError, match="items_fts"):
        build_artifact(sample_corpus_path, prior_artifact_dir=None, output_root=output_root, embedder=fake_embedder)

    assert not (output_root / "current").exists()


def test_source_id_collision_between_non_mergeable_records_is_rejected_not_guessed(tmp_path, fake_embedder):
    # Two records at the identical location where neither text is a substring
    # of the other: they cannot merge, and there is no upstream property that
    # stably distinguishes them across rebuilds. Rather than fabricate an
    # order-dependent identity for one of them, both are excluded and reported
    # as rejected.
    records = [
        {
            "bookTitle": "Collision Book",
            "authors": ["Some Author"],
            "type": "Highlight",
            "location": "200-200",
            "dateAdded": "2022-01-01T00:00:00.000Z",
            "text": "apples",
            "checksum": "eeee0000000000000000000000000001",
        },
        {
            "bookTitle": "Collision Book",
            "authors": ["Some Author"],
            "type": "Highlight",
            "location": "200-200",
            "dateAdded": "2022-01-01T00:00:01.000Z",
            "text": "oranges",
            "checksum": "eeee0000000000000000000000000002",
        },
    ]
    corpus_path = tmp_path / "collision.json"
    corpus_path.write_text(json.dumps(records))

    result = build_artifact(corpus_path, prior_artifact_dir=None, output_root=tmp_path / "artifact", embedder=fake_embedder)

    assert len(result.items) == 0
    assert result.manifest.added_count == 0
    assert result.manifest.rejected_count == 2
    assert any("collision" in w for w in result.manifest.warnings)


def test_interrupted_build_leaves_no_promoted_artifact(tmp_path, sample_corpus_path, fake_embedder, monkeypatch):
    output_root = tmp_path / "artifact"

    def _boom(*args, **kwargs):
        raise RuntimeError("simulated interruption")

    monkeypatch.setattr("marginalia.ingest.build.build_fts_index", _boom)

    with pytest.raises(RuntimeError):
        build_artifact(sample_corpus_path, prior_artifact_dir=None, output_root=output_root, embedder=fake_embedder)

    assert not (output_root / "current").exists()
    builds_dir = output_root / "builds"
    assert not builds_dir.exists() or list(builds_dir.iterdir()) == []


def test_interrupted_sync_leaves_prior_artifact_promoted_and_usable(
    tmp_path, sample_corpus_path, fake_embedder, monkeypatch
):
    output_root = tmp_path / "artifact"
    first = build_artifact(sample_corpus_path, prior_artifact_dir=None, output_root=output_root, embedder=fake_embedder)
    prior_target = Path(first.artifact_dir).resolve()

    def _boom(*args, **kwargs):
        raise RuntimeError("simulated interruption")

    monkeypatch.setattr("marginalia.ingest.build.build_fts_index", _boom)

    with pytest.raises(RuntimeError):
        build_artifact(
            sample_corpus_path, prior_artifact_dir=Path(first.artifact_dir), output_root=output_root, embedder=fake_embedder
        )

    current = output_root / "current"
    assert current.resolve() == prior_target
    assert (current / "manifest.json").exists()


def test_merged_count_reflects_absorbed_records_not_merged_clusters(tmp_path, fake_embedder):
    # Three overlapping highlights on the same book/location band collapse into
    # one ContextItem, absorbing two source records.
    records = [
        {
            "bookTitle": "Overlap Book",
            "authors": ["Some Author"],
            "type": "Highlight",
            "location": "100-100",
            "dateAdded": "2022-01-01T00:00:00.000Z",
            "text": "a",
            "checksum": "dddd0000000000000000000000000001",
        },
        {
            "bookTitle": "Overlap Book",
            "authors": ["Some Author"],
            "type": "Highlight",
            "location": "100-101",
            "dateAdded": "2022-01-01T00:00:01.000Z",
            "text": "a b",
            "checksum": "dddd0000000000000000000000000002",
        },
        {
            "bookTitle": "Overlap Book",
            "authors": ["Some Author"],
            "type": "Highlight",
            "location": "100-102",
            "dateAdded": "2022-01-01T00:00:02.000Z",
            "text": "a b c",
            "checksum": "dddd0000000000000000000000000003",
        },
    ]
    corpus_path = tmp_path / "overlap.json"
    corpus_path.write_text(json.dumps(records))

    result = build_artifact(corpus_path, prior_artifact_dir=None, output_root=tmp_path / "artifact", embedder=fake_embedder)

    assert len(result.items) == 1
    assert result.manifest.merged_count == 2
    assert result.manifest.rejected_count == 0


def test_embedding_model_and_revision_are_recorded_not_a_latest_alias(tmp_path, sample_corpus_path, fake_embedder):
    output_root = tmp_path / "artifact"
    result = build_artifact(sample_corpus_path, prior_artifact_dir=None, output_root=output_root, embedder=fake_embedder)

    manifest = json.loads((Path(result.artifact_dir) / "manifest.json").read_text())
    assert manifest["embedding_model"] == fake_embedder.model_name
    assert manifest["embedding_revision"] == fake_embedder.model_revision
    assert manifest["embedding_revision"] != "latest"
