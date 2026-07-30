from __future__ import annotations

from pathlib import Path

from marginalia.cli.main import main


def test_ingest_command_runs_end_to_end_against_fixture(tmp_path, sample_corpus_path, fake_embedder, monkeypatch, capsys):
    monkeypatch.setattr("marginalia.ingest.build.SentenceTransformerEmbedder", lambda *a, **kw: fake_embedder)

    output_root = tmp_path / "artifact"
    exit_code = main(
        ["--artifact-root", str(output_root), "ingest", "--corpus", str(sample_corpus_path)]
    )

    assert exit_code == 0
    assert (output_root / "current" / "manifest.json").exists()

    captured = capsys.readouterr()
    assert "Built artifact at" in captured.out
    assert "merged=1" in captured.out


def test_sync_command_runs_diff_and_promote_against_prior_artifact(
    tmp_path, sample_corpus_path, fake_embedder, monkeypatch, capsys
):
    monkeypatch.setattr("marginalia.ingest.build.SentenceTransformerEmbedder", lambda *a, **kw: fake_embedder)

    output_root = tmp_path / "artifact"
    ingest_exit_code = main(
        ["--artifact-root", str(output_root), "ingest", "--corpus", str(sample_corpus_path)]
    )
    assert ingest_exit_code == 0
    capsys.readouterr()

    sync_exit_code = main(
        ["--artifact-root", str(output_root), "sync", "--corpus", str(sample_corpus_path)]
    )

    assert sync_exit_code == 0
    captured = capsys.readouterr()
    assert "Built artifact at" in captured.out
    assert "added=0 changed=0 deleted=0" in captured.out


def test_sync_command_without_a_prior_artifact_fails_with_a_clear_message(
    tmp_path, sample_corpus_path, fake_embedder, monkeypatch, capsys
):
    monkeypatch.setattr("marginalia.ingest.build.SentenceTransformerEmbedder", lambda *a, **kw: fake_embedder)

    output_root = tmp_path / "artifact"
    exit_code = main(["--artifact-root", str(output_root), "sync", "--corpus", str(sample_corpus_path)])

    assert exit_code == 1
    assert not (output_root / "current").exists()
    captured = capsys.readouterr()
    assert "No existing artifact" in captured.err
