<!--
generated-by: ai-code-review-instruction-generator
analyzed-head: <full sha of HEAD at analysis time>
analyzed-at: <YYYY-MM-DD>
fix-commits-reviewed: <n>   guidelines: <n>   categories: <n>
format: Claude Code Review REVIEW.md (https://code.claude.com/docs/en/code-review-customize)
Incremental update: fetch_commits.py --since-ref <analyzed-head>, then filter_fix_commits.py --skip-shas-from REVIEW.md
-->

# Review instructions

These instructions are distilled from this repository's own bug-fix history. Every item under
"Always check" is a class of mistake that has shipped here before. Each one names the fix commits
that prove it (`git show <sha>`) and says what to inspect in a diff. When you report a finding
based on an item, cite its ID (e.g. `TZ-2`).

## What Important means here

Reserve Important for changes that would reintroduce one of the failure classes under "Always
check": <repo-specific list, e.g. wrong results on non-UTC hosts, crashes on null input, missing
tenant scoping, config keys out of sync with code>. Style, naming and refactoring suggestions are
Nit at most.

## Cap the nits

Report at most five Nits per review.

## Do not report

- <Noise the fix history showed is not worth review time, e.g. wording in translation files>
- Generated or vendored files (<paths>) and lockfiles
- Anything CI already enforces: lint, formatting, type errors

## Always check

| ID prefix | Category | Items |
|---|---|---|
| `<PFX>` | <Category name> | <n> |

### <PFX> — <Category name>

<One sentence: why this category matters in this codebase.>

#### <PFX>-1 <Guideline stated as an imperative rule>
- **Why:** <Failure mode and its impact, generalized>. Evidence: `<sha>` (<few-word gloss>), `<sha>` (<gloss>).
- **Look for:**
  - <Concrete, diff-oriented check naming code shapes / APIs / file areas in this repo>
  - <Another check>

<!-- Human-maintained sections below are preserved across regenerations. -->
