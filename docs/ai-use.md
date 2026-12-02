# Use of generative AI (DESIGN §3.4)

Commits in this repository carry no AI trailers (owner's rule since 2026-11-29: no
commit trailers). This file is the record instead. Each change adds a row here in the
same commit, or in the next commit when the row has to cite the commit's own hash.

Model: Anthropic Claude Opus 5.5 (`claude-opus-5-5`) in Claude Code, unless noted.
The owner directed every task. Expected verdicts and catalog classes were written by the
model and accepted by the owner; no second human reviewer has checked them yet (DESIGN §5.1, §12).

## Retroactive record (review m-09)

The first two commits had no `AI-Assisted:` trailer, while the commits from `ff2f62e`
to `03aa0e6` did. History is not rewritten; this table records all of them.

| commits | date | what the model produced |
|---|---|---|
| `cc9dcab`, `9076369` | 2026-11-29 | DESIGN.md, README.md and LICENSE drafts, and the revision after the design review. Commits made in the owner's main session |
| `ff2f62e` … `eaf5b4c` | 2026-11-29 | Design supplement: fact re-checks, lineage table, prior work, cost estimates |
| `3707a58` … `03aa0e6` | 2026-11-29 | v0.1 implementation: code, catalog, Checkov map, fixtures, policies, tests, CI, docs |
| `c3e12f0` … `73f3473` | 2026-11-29 | Fixes for the v0.1 implementation review (IMPL-REVIEW): code, fixtures, policies, tests, CI |
| `ffb1a74` | 2026-11-29 | This file, and the documentation updates for the implementation review |
| `b6f0a30` … `36c22ed` | 2026-11-30 | v0.2 emulator runtime: guard and egress gate, backends, deploy, runtime checks, scoring, report, adjudication form, tests, CI, docs. Model: Claude Opus 5.5 (`claude-opus-5-5`) in Claude Code |
| `28ac82b` … `d041efd` | 2026-11-30 | Fixes for the v0.2 implementation review (IMPL-REVIEW-v0.2): runtime checks, Q_v,b scoring, failure handling, cleanup records, run identity, container socket samples, CI job, catalog notes, tests. Same model and tool |
| The commit that adds this row | 2026-11-30 | README, DESIGN and this file updated for that review, with the rerun results kept under `releases/v0.2.0/` |
| `ac27837` … this release | 2026-12-02 – 12-03 | v0.3: scan commands, read-only allow list, directory planning, new policies and catalog text, outputs, install layout, verify command, E judgments and resume, scripts, CI, SECURITY.md, CHANGELOG.md, README, DESIGN, docs/verification.md. Model: Claude Opus 5.5 (`claude-opus-5-5`) in Claude Code. Verification runs (public modules, emulators) were executed, not generated |

## Not used for

- Judging: no verdict, score or report value comes from an LLM call.
- Results: no LLM is called at run time, so results do not depend on a model version.
