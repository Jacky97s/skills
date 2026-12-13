---
name: ai-code-review-instruction-generator
description: Mine a git repository's bug-fix history (fix:/hotfix/bugfix/revert commits and hotfix/* merges) and distill it into a REVIEW.md of reusable, evidence-backed code review guidelines in Claude Code Review format, which other AI reviewers (Codex, Cursor, GitHub Copilot, GitLab Duo) can also use. Use this whenever the user wants to create or refresh REVIEW.md, generate AI code review rules or instructions from past bugs, turn incident/hotfix history into a review checklist, "learn from our fix commits", stop the same class of bug from recurring, or wire review guidelines into AGENTS.md / CLAUDE.md / Copilot / Cursor / Duo, even if they don't say "REVIEW.md". Works on any GitHub or GitLab repo using plain git only.
license: MIT
compatibility: Requires git and Python 3.8+ (standard library only). No network or hosting-platform API needed.
---

# AI Code Review Instruction Generator

Turn a repository's history of *fixes* into a short list of review instructions, so the next AI (or human) reviewer catches the same **class** of mistake before it ships.

The output is `REVIEW.md` at the repo root, in the format Claude Code Review reads (see "REVIEW.md format" below). It is not a bug list, not a changelog and not a test plan. Each guideline names a recurring failure mode, cites the commits that prove it happens here, and tells the reviewer exactly what to look at in a diff.

Treat the target repository as read-only. The only exceptions are writing `REVIEW.md` and any pointer files the user approves. Don't commit, push or open issues unless asked. Put intermediate files (commit lists, notes) in a temp directory, not in the repo.

## Workflow

Run these five steps in order every time. `<skill-dir>` is the directory containing this file.

### Step 1: Fetch commits (script)

```bash
python <skill-dir>/scripts/fetch_commits.py --repo <repo> -o <tmp>/commits.json
```

This dumps every commit in the range with sha, parents, author, date, subject and body. Narrow the range when it makes sense:

| Flag | Use it when |
|---|---|
| `--since 2023-01-01` / `--since "18 months ago"` | History is huge; recent fixes reflect today's code best |
| `--since-ref <sha>` | Incremental run: only commits after `analyzed-head` from REVIEW.md's header comment |
| `--all-refs` | Fixes live on release/maintenance branches that never reached HEAD |

### Step 2: Filter fix and hotfix commits (script)

```bash
python <skill-dir>/scripts/filter_fix_commits.py --commits <tmp>/commits.json --list-only -o <tmp>/fix-list.json
python <skill-dir>/scripts/filter_fix_commits.py --commits <tmp>/commits.json --max-commits 150 -o <tmp>/fixes.json
```

The script keeps a commit if any of these match:
- the message starts with a `fix:` / `fix(scope):` prefix or with Fix/Fixes/Fixed
- the message contains hotfix, bugfix, bug fix or revert
- it is a merge commit whose message names a `hotfix/*` / `bugfix/*` branch, in GitHub, GitLab or plain-git merge format
- it is a commit brought in by such a merge

It drops release/changelog commits and ordinary merges. Diffs leave out lockfiles, vendored code, binaries and build output.

Start with `--list-only --max-commits 0` (0 = no limit) to see the full size and `reason_counts`, then pull diffs for a workable batch. Other useful flags:
- `--skip-shas-from REVIEW.md`: skip commits that are already cited as evidence.
- `--extra-pattern 'regression|crash'`: for teams that don't use `fix:`.
- `--exclude 'locales/*'`: keep a noisy area from drowning the signal.
- `--format md`: read the output as Markdown.

If there are more than ~150 candidates, work in batches of 30–50 and stop once new batches stop producing new root causes. If there are very few (<10), say so. A thin result is better than invented guidelines.

### Step 3: Read each diff and name the underlying problem

For every candidate, decide from the diff (not just the subject line):

- **Is it a real behavioral fix?**
  - Drop features labeled `fix:` to get a patch release. "fix: add X plugin" is common with semantic-release, and it is a feature, not a lesson.
  - Drop typo/doc/comment fixes, formatting, lint-only changes, dependency bumps without code changes, CI tweaks and pure test fixes, unless the change reveals a production mistake.
  - Translation/content wording is usually noise. Keep it only if it shows a *mechanism* failing, e.g. pluralization logic.
- **What was the root cause?** Name the mistake, not the symptom. "Crash on empty list" is *unchecked empty/boundary input*. "Wrong time shown in Sydney" is *local time vs UTC confusion*.
- **What could a reviewer have seen in the original change?** This becomes "Look for". If nothing in the original diff would have tipped off a reviewer, the lesson probably isn't a review guideline.
- **Reverts:** look at what was reverted and why. Reverts often point to a missing compatibility check, migration step or rollout guard.
- **Fix-of-a-fix:** notice when a fix changes lines that an earlier fix touched. Back-and-forth changes are a guideline of their own.

Keep a scratch tally `root cause → [short SHAs]` in the temp directory. `references/taxonomy.md` lists common root-cause families and the diff signals for each (null/boundary, time zones, authorization, config drift, cross-platform paths, races, …). Use it as a vocabulary, not a cage. Create repo-specific categories when the history calls for them.

### Step 4: Summarize into REVIEW.md (Claude Code Review format)

Abstract the tally into guidelines. Then write a new `REVIEW.md` from `assets/REVIEW.template.md`, or merge into the existing one.

**Abstraction rules.** This step is where the value is. A good guideline would have caught the original bug **and** its siblings that haven't happened yet.
- Generalize one level up. "Check `tz()` handles invalid dates" is too narrow. "Guard invalid values before calling platform APIs that throw" is the right altitude. "Write good code" is too high.
- Prefer guidelines backed by 2 or more commits. A single commit qualifies only for serious impact (data loss, security, outage, hotfix/revert); say so in Why.
- Deduplicate: if a reviewer would check two tally entries the same way, they are one guideline. Pool their evidence.
- Group into categories, typically 4–8, ordered by evidence. Aim for roughly 8–25 guidelines in total. A REVIEW.md that's too long gets skimmed.
- Cite 1–6 short SHAs per guideline, most illustrative first, each with a few-word gloss. Add "+N more" for the rest.
- Make "Look for" concrete and diff-oriented: the code shapes, APIs, paths or patterns in *this* repo to inspect.
- Don't paste code from diffs. Don't name individuals. Don't copy secrets, internal hostnames or personal data from commit messages.

**REVIEW.md format.** Claude Code Review reads `REVIEW.md` from the repo root as freeform Markdown, "instructions for reviews alone: what your team wants flagged, at what severity, and what to skip". Follow the structure of Anthropic's documented example and put the guidelines under its "Always check" section:

```markdown
<!-- generated-by / analyzed-head / analyzed-at / counts: see template -->
# Review instructions
<two-sentence intro: derived from fix history; cite IDs in findings>

## What Important means here
<which failure classes below count as Important here; style/naming is Nit at most>

## Cap the nits
Report at most five Nits per review.

## Do not report
- <noise the history showed is not worth review time; generated/vendored paths; what CI enforces>

## Always check
### <PFX> — <Category>
#### <PFX>-<n> <Guideline as an imperative rule>
- **Why:** <failure mode and impact>. Evidence: `abc1234` (gloss), `def5678` (gloss).
- **Look for:**
  - <concrete check in a diff>
```

Every guideline has exactly these three parts: the **rule** (heading), **Why** with SHA evidence, and **Look for**. IDs are stable (`TZ-2`) so review comments can cite them. Keep these Claude Code Review limits in mind:
- Keep the file under 150,000 bytes.
- Use no more than 64 relative Markdown links. Past that, the whole file is skipped, so write SHAs as backticked text, not links.
- Leave general project context to `CLAUDE.md`.

The service reads `REVIEW.md` from the base/default branch, so the change takes effect after it is merged. Docs: https://code.claude.com/docs/en/code-review-customize

**Merging into an existing REVIEW.md** (never regenerate from scratch):
- Keep all existing content, including human-written sections and guidelines without SHA evidence. Never delete a guideline just because this run found no new evidence for it.
- Map each new finding onto an existing guideline when a reviewer would check it the same way. Append the new SHAs, and extend "Look for" only for genuinely new checks.
- Add genuinely new guidelines to the best-fitting category, or to a new one, continuing the ID sequence. Never renumber.
- If the file uses a different structure, keep its structure and add material in its style. Mention the mismatch to the user instead of reformatting their document.
- Update the header comment: analyzed head, date and counts.

### Step 5: Evaluate the result (self-check)

Run the validator, fix what it reports, and run it again until it passes:

```bash
python <skill-dir>/scripts/validate_review.py REVIEW.md --repo <repo>
python <skill-dir>/scripts/validate_review.py REVIEW.md --repo <repo> --baseline-copy <tmp>/REVIEW.before.md  # after a merge
```

The script checks:
- the Claude Code Review sections exist
- every guideline has the three parts
- every cited SHA resolves (`git cat-file -e <sha>^{commit}`)
- IDs are unique and guidelines are grouped under categories
- the size and link limits are respected
- in merge mode, no previous line was lost

It also warns about titles that read like single bug reports, near-duplicate titles and single-evidence guidelines.

Then review by hand what the script can't judge:
- [ ] Each guideline is an abstract, reusable rule that someone reviewing an unrelated feature next month could apply. It is not a bug report or "add a test for X".
- [ ] Each cited commit actually demonstrates its guideline. Spot-check a few with `git show`.
- [ ] No two guidelines would be checked the same way, and the categories don't overlap.
- [ ] "Look for" items are specific to this repo, not generic advice.
- [ ] "Do not report" and "What Important means here" reflect what the history showed.

Report to the user:
- the counts: commits scanned, fix candidates, guidelines and categories
- the validator result
- after a merge: guidelines added, strengthened (new evidence) and untouched

### Then: wire it into the review tools

Claude Code Review reads `REVIEW.md` natively. For other tools, ask which ones the team uses and propose the smallest pointer each needs. `references/agent-integration.md` has snippets for Claude Code (CLAUDE.md), Codex (AGENTS.md), Cursor, GitHub Copilot, GitLab Duo and others. Show the exact files before writing them.
