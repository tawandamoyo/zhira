# 01 — Fresh build: parse → validate → canonicalize → atomic promote → manifest

**Labels:** ready-for-agent

## Parent

docs/PRD-day1-pipeline.md

## What to build

The first working slice of `build_artifact(corpus_path, prior_artifact_dir)`:
given a corpus and no prior artifact, parse the Kindle export against the
schema in docs/PLAN.md §2, validate it, canonicalize each record into a
`ContextItem` (docs/PLAN.md §5.1), build both the SQLite/FTS5 lexical index
and the embeddings matrix (pinned local sentence-transformer, exact revision
recorded), and promote the result atomically only after checksums and record
counts reconcile against the source. A failed or interrupted build must leave
no promoted artifact in a broken state.

Every successful build writes a manifest with the full field list from
docs/PLAN.md §5.2 (artifact/schema version, build timestamp, source path
identifier + checksum, per-kind counts, added/changed/deleted/merged/rejected
counts — all zero except `added` on a fresh build — data-quality warnings,
embedding model name + revision, retrieval config version, per-file checksums,
privacy classification).

`marginalia ingest --corpus PATH` is thin CLI wiring over this function.

`ContextItem` and manifest schema fields are authored/reviewed by Tawanda, not
generated blind by an agent, per the working agreement in docs/PLAN.md §8.

## Acceptance criteria

- [ ] `build_artifact()` parses the invented fixture corpus
      (`tests/fixtures/sample_clippings.json`) into `ContextItem` records with
      deterministic IDs derived from source identity
- [ ] Malformed/unexpected records are reported as data-quality warnings in
      the manifest, not silently dropped
- [ ] The build writes to a temporary location and only promotes atomically
      after validating checksums and count reconciliation against the source
- [ ] An injected build failure (e.g. a simulated interruption mid-write)
      leaves no artifact promoted, and does not corrupt a directory that
      later builds could read
- [ ] The manifest for a successful fresh build contains every field listed
      in docs/PLAN.md §5.2, with correct counts (all new records classified
      as "added")
- [ ] The embedding model name and exact pinned revision are recorded in the
      manifest, not a "latest" alias
- [ ] Both the FTS5 index and the embeddings matrix are present and readable
      in the promoted artifact directory
- [ ] `marginalia ingest --corpus PATH` runs `build_artifact()` end-to-end
      against the fixture corpus without a prior artifact and exits 0
- [ ] Source corpus, generated database, and embeddings are excluded from
      version control (`.gitignore` covers the artifact output directory)

## Blocked by

None - can start immediately
