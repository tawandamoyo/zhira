# 03 — `doctor` command: artifact health inspection

**Labels:** ready-for-agent

## Parent

docs/PRD-day1-pipeline.md

## What to build

A `marginalia doctor` command that inspects an existing promoted artifact
without rebuilding it: reads the manifest, re-validates the recorded file
checksums against what's on disk, and reports any data-quality warnings
captured during the last build. This lets the owner quickly tell whether an
artifact is trustworthy without re-running a full build.

## Acceptance criteria

- [ ] `marginalia doctor` reads the manifest of a promoted artifact and
      prints its key fields (version, build timestamp, counts, embedding
      model + revision, privacy classification)
- [ ] `doctor` recomputes file checksums and reports a mismatch if the
      on-disk artifact doesn't match what the manifest recorded
- [ ] `doctor` surfaces any data-quality warnings recorded in the manifest
- [ ] Running `doctor` against an artifact with no manifest (or a corrupted
      one) fails with a clear, actionable message rather than a stack trace
- [ ] `doctor` does not mutate the artifact or trigger a rebuild

## Blocked by

- 01 — Fresh build: parse → validate → canonicalize → atomic promote → manifest
