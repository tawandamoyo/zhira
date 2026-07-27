# 02 — Sync: added/changed/deleted/merged classification against an existing artifact

**Labels:** ready-for-agent

## Parent

docs/PRD-day1-pipeline.md

## What to build

Extend `build_artifact(corpus_path, prior_artifact_dir)` to diff an incoming
corpus against an existing promoted artifact instead of only handling a fresh
build. Every source record must be classified as added, unchanged, changed,
deleted, or merged, using `source_checksum` (or equivalent content-identity
signal) tracked separately from the deterministic source-identity `id` — an
edited highlight must be detected as a change, never treated as a silent
no-op or a spurious duplicate.

Cover the full sync test matrix from docs/PLAN.md §5.2:

- Unchanged input
- Added highlight
- Edited highlight
- Deleted highlight
- Extended/overlapping highlight
- Changed canonicalization rule
- Changed schema version
- Changed embedding model
- Interrupted build

`marginalia sync --corpus PATH` is thin CLI wiring over this function.

## Acceptance criteria

- [ ] Re-running `build_artifact()` on unchanged input produces a new
      manifest with all records classified "unchanged" and identical output
      indexes (byte-stable where determinism is expected)
- [ ] Adding a new record to the fixture corpus and rebuilding classifies it
      "added", with the prior records still classified per their own status
- [ ] Editing an existing record's text (same source identity, different
      content) is classified "changed", not "added" or a no-op
- [ ] Removing a record from the corpus classifies the corresponding
      artifact entry "deleted", and it no longer appears in search results
      after promotion
- [ ] An extended/overlapping highlight (location range changes but source
      identity persists) is classified correctly per the fixture's intended
      behavior, and merge logic (`merged_source_ids`) is exercised where
      applicable
- [ ] A changed canonicalization rule, changed schema version, and changed
      embedding model each trigger a full rebuild path (not a no-op sync),
      and this is asserted via fixtures with these axes varied
- [ ] An interrupted build during a sync (not just a fresh build) leaves the
      prior artifact promoted and usable
- [ ] The manifest's added/changed/deleted/merged/rejected counts are correct
      for every fixture scenario above
- [ ] `marginalia sync --corpus PATH` runs the diff-and-promote path
      end-to-end against a previously-built fixture artifact

## Blocked by

- 01 — Fresh build: parse → validate → canonicalize → atomic promote → manifest
