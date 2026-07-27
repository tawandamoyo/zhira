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
