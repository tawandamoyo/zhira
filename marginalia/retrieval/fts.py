"""SQLite FTS5 lexical index over ContextItems (docs/PLAN.md §5.2, §5.3)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from marginalia.models import ContextItem

_SCHEMA = """
CREATE TABLE items (
    id TEXT PRIMARY KEY,
    book_id TEXT NOT NULL,
    title TEXT NOT NULL,
    authors TEXT NOT NULL,
    kind TEXT NOT NULL,
    loc_start INTEGER NOT NULL,
    loc_end INTEGER NOT NULL,
    added_at TEXT
);

CREATE VIRTUAL TABLE items_fts USING fts5(
    text,
    content='',
    tokenize='porter unicode61'
);
"""

# items_fts is a contentless FTS5 table: it stores no column values, only the
# full-text index, keyed by rowid. Look up id/metadata via a join against
# `items` on rowid rather than selecting columns from items_fts directly.


def build_fts_index(items: list[ContextItem], db_path: Path) -> None:
    db_path = Path(db_path)
    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(_SCHEMA)
        conn.executemany(
            "INSERT INTO items (id, book_id, title, authors, kind, loc_start, loc_end, added_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    item.id,
                    item.book_id,
                    item.title,
                    ",".join(item.authors),
                    item.kind,
                    item.loc_start,
                    item.loc_end,
                    item.added_at.isoformat() if item.added_at else None,
                )
                for item in items
            ],
        )
        conn.executemany(
            "INSERT INTO items_fts (rowid, text) VALUES ((SELECT rowid FROM items WHERE id = ?), ?)",
            [(item.id, item.text) for item in items],
        )
        conn.commit()
    finally:
        conn.close()
