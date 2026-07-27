# PRD: Day 1 — Trustworthy Context Pipeline

**Status:** ready-for-agent
**Source:** docs/PLAN.md §3, §5.1–5.3, §6.1–6.2, §9 (Day 1)

## Problem Statement

Tawanda has ~13,156 Kindle highlights and 1,101 notes across 299 books sitting
in a single flat JSON export. There is no way to turn that export into
something queryable, and no way to trust that a queryable version stays
correct as the export changes — an edited highlight, a deleted one, a new
book added later. Without a normalized, versioned artifact with provenance,
every later feature (search, ask, brief, MCP, evals) is built on an unverified
foundation, and any claim made in the eventual PostHog application about
"idempotent ingest" or "reliable context delivery" would be unverifiable
rather than demonstrated.

## Solution

Build the ingest → normalize → sync → atomic-artifact pipeline described in
docs/PLAN.md §5, plus the two baseline retrieval methods (BM25, dense) needed
to prove the artifact is actually searchable. The pipeline turns the raw
Kindle export into a versioned context artifact (manifest + SQLite/FTS5 index
+ embeddings matrix) that reconciles counts against the source, handles
additions/edits/deletions correctly, never leaves a broken artifact in place
after a failed build, and reports data-quality issues instead of hiding them.
A `doctor` command inspects the artifact and reports its health. Two invented,
non-personal fixtures back a public contract test suite; a local benchmark
runner exercises the same pipeline against the real private corpus.

This is infrastructure, not the product experience — `ask`/`brief`/MCP land in
Day 2 on top of this artifact.

## User Stories

1. As the project owner, I want the Kindle export parsed against a strict
   schema, so that malformed or unexpected records are surfaced instead of
   silently corrupting the artifact.
2. As the project owner, I want each parsed record canonicalized into a
   `ContextItem`, so that downstream consumers share one normalized shape
   regardless of source quirks.
3. As the project owner, I want deterministic IDs derived from source
   identity, so that re-running ingest on unchanged input produces byte-stable
   output.
4. As the project owner, I want content-identity tracked separately from
   source-identity, so that an edited highlight is recognized as a change, not
   a silent no-op or a spurious duplicate.
5. As the project owner, I want a sync that classifies every source record as
   added, unchanged, changed, deleted, or merged, so that I can audit exactly
   what a rebuild will do before it does it.
6. As the project owner, I want counts to reconcile from source file to
   artifact, so that I never wonder whether data went missing during a build.
7. As the project owner, I want builds written to a temporary location and
   promoted atomically only after validation, so that a crash or bad build
   never leaves me with a half-written or unusable artifact.
8. As the project owner, I want a failed build to leave the previous artifact
   untouched and usable, so that ingest failures never take down search.
9. As the project owner, I want every successful build to emit a manifest with
   version, timestamp, source checksum, per-kind counts, added/changed/
   deleted/merged/rejected counts, data-quality warnings, embedding model
   name+revision, retrieval config version, and file checksums, so that any
   artifact is self-describing and auditable without re-reading the source.
10. As the project owner, I want data-quality problems (missing dateAdded,
    unexpected fields, encoding issues) reported as warnings rather than
    causing silent drops, so that I know the true shape of my data.
11. As the project owner, I want a `doctor` command that inspects an existing
    artifact and reports its manifest, checksum validity, and any warnings, so
    that I can quickly tell whether an artifact is trustworthy without
    re-running a build.
12. As the project owner, I want a BM25 baseline over the SQLite FTS5 index,
    so that lexical search works before any embedding model is involved.
13. As the project owner, I want a dense retrieval baseline using a pinned
    local sentence-transformer, so that semantic search works and is
    reproducible across machines and time.
14. As the project owner, I want the embedding model name and exact revision
    pinned and recorded in the manifest, so that retrieval results are
    reproducible and I never depend on a "latest" alias.
15. As the project owner, I want `search` to consume the artifact rather than
    reimplementing parsing or indexing, so that CLI and future consumers
    (MCP, Day 2 features) share one retrieval core.
16. As the project owner, I want invented, non-personal fixtures covering the
    sync test matrix (unchanged, added, edited, deleted, extended/overlapping
    highlight, changed canonicalization rule, changed schema version, changed
    embedding model, interrupted build), so that the pipeline's correctness is
    demonstrated publicly without exposing my private highlights.
17. As the project owner, I want a public contract test suite runnable in CI
    from a clean checkout with locked dependencies, so that anyone can verify
    the pipeline's lifecycle correctness without access to my private corpus.
18. As the project owner, I want a local benchmark runner that exercises the
    pipeline against my real corpus, so that I can validate behavior at true
    scale (13,156 highlights, 299 books) without ever committing that data.
19. As the project owner, I want a pinned dependency lockfile, so that the
    build and its results are reproducible later.
20. As the project owner, I want the source corpus, generated database,
    embeddings, and any private trace excluded from version control by
    default, so that I can't accidentally commit personal reading data.
21. As the project owner, I want ingest/sync to run as CLI commands
    (`marginalia ingest --corpus PATH`, `marginalia sync --corpus PATH`,
    `marginalia doctor`), so that the pipeline is directly operable without
    writing a script each time.
22. As the project owner, I want the five product-job baselines (recover a
    remembered passage, compare treatments across books, pick a book to
    revisit, produce a cited note, find cross-book tension) and the 15–25
    retrieval gold-set questions recorded before viewing any retrieval output,
    so that Day 2 evaluation has an untainted frozen dev/test split to work
    against.
23. As the project owner, I want the `ContextItem` and manifest schemas
    designed and reviewed by me rather than generated blind by an agent, so
    that I can defend the context boundaries in the eventual application and
    findings article.

## Implementation Decisions

- **Primary seam — `build_artifact(corpus_path, prior_artifact_dir) -> BuildResult`**:
  a single orchestrating entry point covering parse → validate → canonicalize
  → dedup/merge → sync classification → index build (FTS5 + embeddings) →
  validate → atomic promote. `BuildResult` (or equivalent) carries the
  manifest fields from §5.2 (counts by kind, added/changed/deleted/merged/
  rejected, warnings, checksums) so tests can assert on it directly without
  reaching into files. This is the seam the contract test suite (§6.1) and
  the sync test matrix (§5.2) exercise. `marginalia ingest`, `marginalia
  sync`, and `marginalia doctor` are thin CLI wiring over this function (and
  over reading a manifest for `doctor`) and are not independently tested
  beyond a smoke-level check that wiring doesn't crash.
- **Secondary seam — `search(query, artifact_dir, mode) -> list[SearchResult]`**:
  a separate entry point for retrieval, parameterized by `mode` (`bm25`,
  `dense`; hybrid/RRF is out of scope for Day 1, arriving Day 2). This is
  where the BM25 and dense baselines are exercised and where Day 2's hybrid
  mode and the MCP tools will plug in later without touching lifecycle code.
- **Modules**: `marginalia/ingest` (parse, validate, canonicalize, dedup,
  sync, atomic promote, manifest writer), `marginalia/retrieval` (BM25 over
  FTS5, dense over sentence-transformer, shared `search` entry point),
  `marginalia/cli` (command wiring only). `marginalia/eval` gets the contract
  test harness and local benchmark runner scaffolding, populated further in
  Day 2.
- **`ContextItem` shape**: as specified in PLAN.md §5.1 — `id`, `source_id`,
  `source_checksum`, `kind` (highlight|note), `text`, `book_id`, `title`,
  `authors`, `loc_start`, `loc_end`, `added_at`, `merged_source_ids`. IDs are
  deterministic from source identity; content-identity (via `source_checksum`
  or equivalent) is tracked separately so edits are detected explicitly rather
  than inferred from ID equality.
- **Manifest schema**: exactly the field list in PLAN.md §5.2 (artifact/schema
  version, build timestamp, source path identifier + checksum, per-kind
  counts, added/changed/deleted/merged/rejected counts, data-quality warnings,
  embedding model name + revision, retrieval config version, per-file
  checksums, privacy classification).
- **Atomicity**: build into a temp directory, validate (checksums, count
  reconciliation) before promotion, then promote via atomic rename/swap. A
  build that fails validation must not touch the currently-promoted artifact.
- **Artifact storage**: SQLite + FTS5 for the lexical index; a separate
  embeddings matrix + item-id map for dense retrieval (flat numpy, no ANN
  service — corpus size doesn't warrant it per §5.3).
- **Embedding model**: a single pinned local sentence-transformer, exact
  revision recorded in the manifest; no "latest" aliasing anywhere in code or
  docs.
- **Fixtures**: `tests/fixtures/sample_clippings.json` (already present)
  extended as needed to cover the full sync test matrix from §5.2 — unchanged,
  added, edited, deleted, extended/overlapping highlight, changed
  canonicalization rule, changed schema version, changed embedding model,
  interrupted build. All fixture content is invented, not copied from the
  private corpus or from real books.
- **Dependency pinning**: lockfile committed; `pyproject.toml` versions
  tightened as the real dependency set stabilizes during implementation.

## Testing Decisions

- A good test here asserts on `BuildResult`/manifest contents and on
  `search()` output shape and ranking behavior — not on internal function
  calls, SQL statements, or embedding vector internals. Tests should survive a
  rewrite of the indexing internals as long as the manifest and search
  contracts hold.
- `marginalia/ingest` is tested through `build_artifact()` against the
  fixture corpus, covering the full sync test matrix from §5.2. This is the
  contract test suite referenced in PLAN.md §6.1 and §11.1 ("all public tests
  pass from a clean checkout with locked dependencies").
- `marginalia/retrieval` is tested through `search()` against the fixture
  corpus for both `bm25` and `dense` modes — basic sanity (known query surfaces
  a known fixture item) rather than quality benchmarking, since the 15–25
  question gold-set evaluation is a Day 2 concern per §6.2 and §9.
- No prior test suite exists in this repo yet (tests/fixtures/sample_
  clippings.json is the only artifact present); this PRD establishes the
  first tests, using pytest per pyproject.toml's existing `dev` dependency
  group and `testpaths = ["tests"]` config.
- CI (public, non-private) runs the contract test suite against fixtures only;
  the local benchmark runner against the real private corpus is explicitly
  out of CI and run manually.
- Tawanda personally authors the `ContextItem`/manifest schema definitions and
  reviews the sync classification logic and fixture design before agent-
  written plumbing is accepted, per the working agreement in docs/PLAN.md §8.

## Out of Scope

- Hybrid retrieval / reciprocal rank fusion (Day 2, §5.3 item 4).
- MMR (explicitly a stretch/cuttable experiment per §5.3 and §10).
- `ask`, `brief`, citations, generation, abstention (Day 2/3).
- MCP server and tools (Day 2).
- The reading-synthesis skill (Day 2).
- Agent-behavior evaluation and traces (Day 2).
- Product dogfooding of the five user jobs (Day 3), though the jobs and
  baseline methods must be *recorded* in Day 1 per §9 so Day 3 has something
  to compare against.
- README, architecture diagram, findings article, application submission
  (Day 3).
- Any web UI, multi-provider abstraction, managed vector database, or general
  third-party corpus support (explicitly cut per §10).

## Further Notes

- This PRD scopes only the Day 1 slice of docs/PLAN.md, which remains the
  single source of truth for the whole project; if implementation here
  changes direction from what PLAN.md describes, PLAN.md must be updated in
  the same commit (per its own header instruction).
- Two seams were chosen deliberately over one: lifecycle/contract concerns
  (`build_artifact`) and retrieval concerns (`search`) are different enough in
  nature (correctness/reconciliation vs. ranking quality) that forcing them
  behind a single entry point would blur what a test failure is actually
  telling you. CLI commands remain untested wiring in both cases.
- No issue tracker is configured for this repository (no GitHub remote,
  no Linear/Jira integration set up) at PRD-writing time, so this PRD is
  saved locally at `docs/PRD-day1-pipeline.md` rather than published. If a
  tracker is set up later, this file's content is the source for that issue.
