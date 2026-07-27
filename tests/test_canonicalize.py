from __future__ import annotations

from datetime import datetime, timezone

from marginalia.ingest.canonicalize import canonicalize, derive_book_id, normalize_author, normalize_title
from marginalia.ingest.parse import RawRecord, parse_corpus


def test_book_id_canonicalizes_punctuation_and_whitespace_variants():
    id_a = derive_book_id("Thinking, Fast and Slow", ["Daniel Kahneman"])
    id_b = derive_book_id("Thinking Fast and Slow", ["Daniel  Kahneman"])
    assert id_a == id_b


def test_normalize_title_strips_punctuation_and_collapses_whitespace():
    assert normalize_title("Thinking,  Fast   and Slow") == "Thinking Fast and Slow"


def test_normalize_author_collapses_internal_whitespace():
    assert normalize_author("Daniel  Kahneman") == "Daniel Kahneman"


def test_overlapping_highlight_is_merged_into_superset(sample_corpus_path):
    from marginalia.ingest.canonicalize import canonicalize

    parsed = parse_corpus(sample_corpus_path)
    items, warnings, rejected = canonicalize(parsed.records)

    # 7 raw records -> 1 merge (the two overlapping "Thinking, Fast and Slow"
    # highlights) -> 6 items
    assert len(items) == 6
    assert any("merged" in w for w in warnings)

    merged_item = next(i for i in items if i.merged_source_ids)
    assert merged_item.text == (
        "Nothing in life is as important as you think it is while you are "
        "thinking about it. This is the essence of the focusing illusion."
    )
    assert len(merged_item.merged_source_ids) == 1


def test_note_at_same_location_as_highlight_is_not_merged(sample_corpus_path):
    from marginalia.ingest.canonicalize import canonicalize

    parsed = parse_corpus(sample_corpus_path)
    items, _, _ = canonicalize(parsed.records)

    notes = [i for i in items if i.kind == "note"]
    assert len(notes) == 1
    assert notes[0].merged_source_ids == []


def test_distinct_location_same_book_shares_book_id_without_merging(sample_corpus_path):
    from marginalia.ingest.canonicalize import canonicalize

    parsed = parse_corpus(sample_corpus_path)
    items, _, _ = canonicalize(parsed.records)

    tfs_items = [i for i in items if i.title in ("Thinking, Fast and Slow", "Thinking Fast and Slow")]
    book_ids = {i.book_id for i in tfs_items}
    assert len(book_ids) == 1
    assert len(tfs_items) == 3  # merged pair + note + the 3400-3400 highlight


def _record(text: str, checksum: str, added_at: str) -> RawRecord:
    return RawRecord(
        book_title="Collision Book",
        authors=["Some Author"],
        kind="highlight",
        loc_start=200,
        loc_end=200,
        text=text,
        checksum=checksum,
        added_at=datetime.fromisoformat(added_at.replace("Z", "+00:00")).astimezone(timezone.utc),
    )


def test_colliding_records_at_identical_slot_are_rejected_not_assigned_an_id():
    # Same book/kind/location, neither text a substring of the other: there is
    # no stable upstream discriminator, so both are excluded rather than
    # assigned an order-dependent identity.
    a = _record("apples", "cccc0000000000000000000000000001", "2022-01-01T00:00:00Z")
    b = _record("oranges", "cccc0000000000000000000000000002", "2022-01-01T00:00:01Z")

    items, warnings, rejected = canonicalize([a, b])

    assert items == []
    assert rejected == 2
    assert any("collision" in w for w in warnings)


def test_colliding_record_rejection_is_stable_regardless_of_input_order():
    a = _record("apples", "cccc0000000000000000000000000001", "2022-01-01T00:00:00Z")
    b = _record("oranges", "cccc0000000000000000000000000002", "2022-01-01T00:00:01Z")

    forward_items, _, forward_rejected = canonicalize([a, b])
    reversed_items, _, reversed_rejected = canonicalize([b, a])

    assert forward_items == reversed_items == []
    assert forward_rejected == reversed_rejected == 2
