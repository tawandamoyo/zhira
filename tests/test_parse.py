from __future__ import annotations

import json

from tests.conftest import FIXTURES_DIR

from marginalia.ingest.parse import parse_corpus


def test_valid_fixture_parses_all_records(sample_corpus_path):
    result = parse_corpus(sample_corpus_path)
    assert result.rejected_count == 0
    assert len(result.records) == 7


def test_malformed_records_are_rejected_with_warnings_not_dropped_silently():
    result = parse_corpus(FIXTURES_DIR / "malformed_clippings.json")

    # missing location, bad type, bad location format, empty authors
    assert result.rejected_count == 4
    assert len(result.records) == 2

    # every rejection produced a traceable warning
    assert len(result.warnings) >= result.rejected_count
    joined = "\n".join(result.warnings)
    assert "missing required field" in joined
    assert "unknown type" in joined
    assert "malformed location" in joined
    assert "authors must be a non-empty list" in joined


def test_missing_date_added_is_a_soft_warning_not_a_rejection():
    result = parse_corpus(FIXTURES_DIR / "malformed_clippings.json")
    titles = [r.book_title for r in result.records]
    assert "No Date Added" in titles
    no_date_record = next(r for r in result.records if r.book_title == "No Date Added")
    assert no_date_record.added_at is None
    assert any("missing dateAdded" in w for w in result.warnings)


def _record(**overrides) -> dict:
    base = {
        "bookTitle": "Some Book",
        "authors": ["Some Author"],
        "type": "Highlight",
        "location": "1-2",
        "dateAdded": "2022-01-01T00:00:00.000Z",
        "text": "Some text.",
        "checksum": "cccc0000000000000000000000000001",
    }
    base.update(overrides)
    return base


def test_wrong_field_types_are_rejected_with_warnings_not_crashes(tmp_path):
    records = [
        _record(location=1200),
        _record(type=["Highlight"]),
        _record(bookTitle=42),
        _record(authors=[7]),
        _record(text=123),
        _record(checksum=None),
        _record(dateAdded=12345),
    ]
    corpus_path = tmp_path / "bad_types.json"
    corpus_path.write_text(json.dumps(records))

    result = parse_corpus(corpus_path)

    assert result.rejected_count == len(records)
    assert len(result.records) == 0
    assert result.total_count == len(records)


def test_unexpected_extra_field_is_a_soft_warning_not_a_rejection(tmp_path):
    corpus_path = tmp_path / "extra_field.json"
    corpus_path.write_text(json.dumps([_record(unexpectedField="surprise")]))

    result = parse_corpus(corpus_path)

    assert result.rejected_count == 0
    assert len(result.records) == 1
    assert any("unexpected field" in w for w in result.warnings)
