# 05 — Dense search over pinned sentence-transformer embeddings

**Labels:** ready-for-agent

## Parent

docs/PRD-day1-pipeline.md

## What to build

The second mode of the `search(query, artifact_dir, mode)` seam:
`mode="dense"`, querying the embeddings matrix built as part of the artifact
in issue 01 via the same pinned local sentence-transformer used at build
time. Implemented as a normalized matrix multiplication against the flat
numpy embeddings matrix — no ANN service, per docs/PLAN.md §5.3.

`marginalia search QUERY --mode dense` (or equivalent flag) is thin CLI
wiring over `search(..., mode="dense")`.

## Acceptance criteria

- [ ] `search(query, artifact_dir, mode="dense")` embeds the query with the
      same pinned model/revision recorded in the artifact manifest and
      returns results ranked by similarity
- [ ] A paraphrased query (no lexical overlap with a fixture item's text, but
      semantically related) surfaces that item, demonstrating dense search
      finds what BM25 (issue 04) would miss
- [ ] `search()` fails clearly if the artifact's recorded embedding model
      doesn't match what's available at query time, rather than silently
      producing garbage rankings
- [ ] `marginalia search QUERY --mode dense` runs end-to-end against a
      fixture artifact built by issue 01 and prints ranked results

## Blocked by

- 01 — Fresh build: parse → validate → canonicalize → atomic promote → manifest
