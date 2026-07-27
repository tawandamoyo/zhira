# 04 — BM25 search over the FTS5 index

**Labels:** ready-for-agent

## Parent

docs/PRD-day1-pipeline.md

## What to build

The first mode of the `search(query, artifact_dir, mode)` seam:
`mode="bm25"`, querying the SQLite FTS5 index built as part of the artifact
in issue 01. This is a separate entry point from `build_artifact()` — it only
reads a promoted artifact and returns ranked results, so it will be the same
retrieval core the CLI, and later MCP tools, both call.

`marginalia search QUERY` is thin CLI wiring over `search(..., mode="bm25")`.

## Acceptance criteria

- [ ] `search(query, artifact_dir, mode="bm25")` returns ranked results from
      the FTS5 index, each carrying enough metadata to trace back to a
      `ContextItem` (book, location, kind)
- [ ] A query matching a known fixture item's text surfaces that item in the
      results
- [ ] A query with no lexical match returns an empty result set, not an error
- [ ] `search()` reads only the promoted artifact directory — it does not
      reach into ingest/sync internals or reimplement parsing
- [ ] `marginalia search QUERY` runs end-to-end against a fixture artifact
      built by issue 01 and prints ranked results

## Blocked by

- 01 — Fresh build: parse → validate → canonicalize → atomic promote → manifest
