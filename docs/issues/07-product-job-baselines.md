# 07 — Product-job baselines and retrieval gold-set recording

**Labels:** human-authored (not ready-for-agent)

## Parent

docs/PRD-day1-pipeline.md

## What to build

Not a code change. Record, before viewing any retrieval output:

- The five product jobs from docs/PLAN.md §3, each with: the real question,
  current method and approximate time required, what a useful answer must
  contain, whether Marginalia completed it, time required with Marginalia,
  and missing/misleading evidence
- 15–25 answerable retrieval gold-set questions from real memories/information
  needs, covering direct recall, paraphrase, proper nouns, cross-book themes,
  and structured filters, labeled per the pooling/judging method in
  docs/PLAN.md §6.2 (pool from BM25/dense/hybrid/book-local sampling/manual
  discovery, shuffle before judging, freeze a dev/test split before tuning)

This is explicitly owned by Tawanda per the working agreement in
docs/PLAN.md §8 — an agent should not author the questions or judgments, since
the point is an untainted, independently-created gold set that Day 2/3
evaluation depends on.

## Acceptance criteria

- [ ] Five product-job records exist with all fields above filled in
- [ ] 15–25 gold-set questions are recorded with category (direct recall,
      paraphrase, proper noun, cross-book theme, structured filter)
- [ ] Candidates were pooled from multiple retrieval methods and shuffled
      before judging, per docs/PLAN.md §6.2
- [ ] A frozen development/test split is recorded before any retrieval tuning
      begins
- [ ] The labeling method and any known incompleteness are documented
      alongside the gold set

## Blocked by

None - can start immediately (independent of the code slices; needs issue 04/05's
search to exist only if pooling candidates from BM25/dense output, but manual
discovery and book-local sampling can proceed without them)
