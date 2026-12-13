---
name: ai-code-review-instruction-generator
description: Mine a git repository's bug-fix history (fix:/hotfix/bugfix/revert commits and hotfix/* merges) and distill it into a REVIEW.md of reusable, evidence-backed code review guidelines for AI reviewers (Claude Code, Codex, Cursor, GitHub Copilot, GitLab Duo). Use this whenever the user wants to create or refresh REVIEW.md, generate AI code review rules or instructions from past bugs, turn incident/hotfix history into a review checklist, "learn from our fix commits", stop the same class of bug from recurring, or wire review guidelines into AGENTS.md / CLAUDE.md / Copilot / Cursor / Duo — even if they don't say "REVIEW.md". Works on any GitHub or GitLab repo using plain git only.
license: MIT
compatibility: Requires git and Python 3.8+ (standard library only). No network or hosting-platform API needed.
---

# AI Code Review Instruction Generator

Turn a repository's history of *fixes* into a short list of review guidelines, so that the next AI (or human) reviewer catches the same **class** of mistake before it ships.

The output is `REVIEW.md` at the repo root. It is not a bug list, not a changelog and not a test plan. Each guideline names a recurring failure mode, cites the commits that prove it happens here, and tells the reviewer exactly what to look at in a diff.

## Workflow

1. Collect candidate fix commits with the bundled script.
2. Read each candidate's message and diff; discard noise; label the root cause.
3. Cluster root causes into categories and write abstract, reusable guidelines.
4. Create `REVIEW.md` or merge into the existing one.
5. Offer to wire `REVIEW.md` into the user's AI review tools.

Treat the target repository as read-only apart from writing `REVIEW.md` (and pointer files the user approves in step 5). Do not commit, push or open issues unless asked.

### 1. Collect candidates

```bash
python <skill-dir>/scripts/collect_fix_commits.py --repo <repo> --list-only --max-commits 1000 -o /tmp/fix-list.json
python <skill-dir>/scripts/collect_fix_commits.py --repo <repo> --max-commits 150 -o /tmp/fixes.json
```

Start with `--list-only` to see the size of the history and the `reason_counts`, then pull diffs for a workable batch. Useful flags:

| Flag | Use it when |
|---|---|
| `--since 2023-01-01` / `--since "18 months ago"` | History is huge; recent fixes reflect today's code best |
| `--since-ref <sha>` | Incremental run: only commits after the last analyzed SHA (stored in REVIEW.md's header comment) |
| `--skip-shas-from REVIEW.md` | Skip commits already cited as evidence |
| `--all-refs` | Fixes live on release/maintenance branches that never reached HEAD |
| `--extra-pattern 'regression\|crash'` | The team doesn't use `fix:` — e.g. ticket-style messages |
| `--exclude 'locales/*'` | A noisy area (translations, generated code) would drown the signal |
| `--format md` | You'd rather read Markdown than JSON |

Detection rules: conventional `fix:`/`fix(scope):`, the words hotfix / bugfix / bug fix / revert, merge commits whose message names a `hotfix/*` or `bugfix/*` branch (GitHub, GitLab and plain-git merge message formats), and the commits those merges brought in. Release/changelog commits are dropped by default (`--include-release` keeps them). Lockfiles, vendored code, binaries and build output are omitted from diffs.

If there are more than ~150 candidates, don't try to read everything in one pass. Read in batches of 30–50, keep a running tally (see step 2), and stop once new batches stop producing new root causes — the long tail is usually one-offs. If the repo has very few fix commits (<10), say so: the result will be thin, and that is better than inventing guidelines.

### 2. Read and label each fix

For every candidate, answer from the diff (not just the subject line):

- **Is it a real behavioral fix?** Some teams (semantic-release users especially) label new features `fix:` to get a patch release — "fix: add X plugin" is a feature, not a lesson; drop it unless the diff corrects existing behavior. Also drop typo/doc/comment fixes, formatting, lint-only, dependency bumps without code changes, CI-config tweaks, and pure test fixes — unless the test fix reveals a production mistake. Translation/content corrections are usually noise too; keep them only if they show a *mechanism* failing (e.g. pluralization logic).
- **What was the root cause?** Name the mistake, not the symptom. "Crash on empty list" → *unchecked empty/boundary input*. "Wrong time shown in Sydney" → *local-time vs UTC confusion*.
- **What would a reviewer have needed to notice?** This becomes the "Look for" section later. If you can't say what a reviewer could have seen in the original diff, the lesson probably isn't a review guideline.
- **Reverts:** look at what was reverted and why. A revert of a feature often means a missing compatibility check, migration step or rollout guard.

Keep a scratch tally like `root-cause → [short SHAs]`. `references/taxonomy.md` lists common root-cause families with signals to look for in diffs; use it as a vocabulary, not a cage — invent a new category when the repo's history demands it (e.g. "locale data shape", "plugin API contract").

### 3. Abstract into guidelines

This step is where the value is. A good guideline would have caught the original bug **and** catches its siblings that haven't happened yet.

- **Generalize one level up.** "Check `tz()` handles invalid dates" is too narrow; "Every public entry point must handle invalid/NaN inputs explicitly instead of passing them to platform APIs that throw" is the right altitude. "Write good code" is too high.
- **Evidence threshold.** Prefer guidelines backed by ≥2 commits. A single commit qualifies only if the impact was serious (data loss, security, outage, hotfix/revert) — mark those clearly.
- **Deduplicate.** Two tallies that a reviewer would check the same way are one guideline. Merge them and pool the evidence.
- **Group into categories** (typically 4–8), ordered by evidence count. Aim for roughly 8–25 guidelines in total; a long REVIEW.md gets skimmed, which defeats the purpose.
- **Cite 1–5 short SHAs per guideline** (most illustrative first) with a few-word gloss each. If there are more, write "+N more".
- **Make "Look for" concrete and diff-oriented**: name the code shapes, APIs, file areas or patterns to inspect in *this* repo. These are what an AI reviewer will actually act on.
- **Don't paste code from the diffs** and don't name individuals. Short identifiers (function or file names) are fine when they make a check concrete.

### 4. Write or merge REVIEW.md

Use the structure in `assets/REVIEW.template.md`. Every guideline has exactly these three parts:

```markdown
### <ID> <Guideline as an imperative sentence>
- **Why:** <the failure mode and its impact>. Evidence: `abc1234` (gloss), `def5678` (gloss).
- **Look for:**
  - <concrete thing to check in a diff>
  - <another>
```

IDs are stable `<CATEGORY-PREFIX>-<n>` (e.g. `TIME-2`) so reviewers can cite them in comments ("violates TIME-2"). The header comment records the analyzed HEAD SHA and date for the next incremental run.

**If REVIEW.md already exists**, merge — never regenerate from scratch:

- Keep all existing content, including human-written sections and guidelines that have no SHA evidence. Never delete a guideline because this run found no new evidence for it.
- Map each new finding onto an existing guideline when a reviewer would check it the same way: append the new SHAs to its evidence and extend "Look for" if the new case adds a genuinely new check.
- Add genuinely new guidelines to the best-fitting category (or a new category), continuing the ID sequence. Never renumber existing IDs.
- If the existing file uses a different format, preserve its structure and add new material in its style; mention the mismatch to the user rather than reformatting their document.
- Update the header comment (analyzed HEAD, date, cumulative counts).
- Finish with a short summary to the user: guidelines added, guidelines strengthened (new evidence), untouched.

For incremental runs use `--since-ref <last analyzed sha> --skip-shas-from REVIEW.md`.

### 5. Wire it into the review tools

REVIEW.md only helps if the reviewer reads it. Ask which tools the team uses, then add the smallest pointer each one needs. `references/agent-integration.md` has copy-paste snippets for Claude Code, Codex (AGENTS.md), Cursor (rules + Bugbot), GitHub Copilot, GitLab Duo, and generic agents. Show the user the exact files you intend to create or edit before writing them.

## Quality bar (check before finishing)

- Every guideline is an abstract, reusable rule — someone reviewing an unrelated feature next month could apply it.
- Every guideline has Why + evidence SHAs that exist (`git cat-file -e <sha>`) + concrete Look-for items.
- No two guidelines would be checked the same way.
- No guideline is just "add a test for X" — tests may appear as one Look-for item, but the rule is about the code.
- Existing REVIEW.md content is intact (diff it if you merged).
- No secrets, internal hostnames or personal data copied from commit messages.
