# 06 — Public contract suite, CI, and dependency lockfile

**Labels:** ready-for-agent

## Parent

docs/PRD-day1-pipeline.md

## What to build

Wire the fixture-backed pytest suite covering issues 01–05 into CI, running
from a clean checkout with locked dependencies. Commit a dependency lockfile
so builds and results are reproducible. Add a local benchmark-runner scaffold
that exercises the same pipeline against the real private corpus — explicitly
excluded from CI, run manually only. Documentation must not claim the private
benchmark runs in public CI (docs/PLAN.md §7).

## Acceptance criteria

- [ ] A dependency lockfile is committed and CI installs from it
- [ ] CI runs the full contract test suite (fresh build, sync matrix, doctor,
      bm25 search, dense search) against `tests/fixtures/sample_clippings.json`
      only — no path to the private corpus exists in CI config
- [ ] All public tests pass from a clean checkout, per docs/PLAN.md §11.1
- [ ] A local benchmark runner script/command exists that points at the real
      corpus path and is documented as manual-only, never invoked by CI
- [ ] README or CI config explicitly states the public/private evaluation
      split so it can't be misread as "private benchmark runs in CI"

## Blocked by

- 01 — Fresh build: parse → validate → canonicalize → atomic promote → manifest
- 02 — Sync: added/changed/deleted/merged classification against an existing artifact
- 03 — `doctor` command: artifact health inspection
- 04 — BM25 search over the FTS5 index
- 05 — Dense search over pinned sentence-transformer embeddings
