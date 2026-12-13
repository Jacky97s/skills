# Making AI reviewers read REVIEW.md

`REVIEW.md` sits at the repository root. Some tools read it natively; most need a one-line pointer
in their own instruction file. Prefer a **pointer** over a copy so there is one source of truth —
except where a tool cannot follow references (noted below), where a generated copy is the fallback.

Show the user the exact file changes before writing them. Tool behavior changes often; the notes
below were checked against vendor docs in December 2026. Re-check the linked docs if something
looks off.

## Contents
- Claude Code (local + Claude Code Review)
- OpenAI Codex (AGENTS.md)
- Cursor (rules, Bugbot)
- GitHub Copilot code review
- GitLab Duo Code Review
- Other agents (Gemini CLI, Windsurf, CodeRabbit, generic)
- Installing this skill in each agent

---

## Claude Code

**Claude Code Review (managed PR review)** reads `REVIEW.md` at the repo root natively, from the base/default branch, never from the PR's own changes. Nothing else is needed. It also reads `CLAUDE.md` as project context. Docs: https://code.claude.com/docs/en/code-review

**Local `/code-review`, `/review` or ad-hoc "review this diff"** sessions read `CLAUDE.md`. Add:

```markdown
## Code review
When reviewing code (PRs, diffs, `/code-review`), apply every guideline in @REVIEW.md and cite guideline IDs in findings.
```

`@REVIEW.md` is Claude Code's import syntax, so the file is loaded into context.

## OpenAI Codex

Codex (CLI, IDE and the GitHub `@codex review` integration) reads `AGENTS.md` files: the root one plus more specific nested ones covering the changed files. For GitHub reviews, the docs use a `## Code Review Rules` section. Add to the root `AGENTS.md`:

```markdown
## Code Review Rules
Follow every guideline in REVIEW.md at the repository root. Cite the guideline ID (e.g. TZ-2) in each finding.
```

If you find Codex isn't opening the referenced file, paste REVIEW.md's guideline headings (one line each) under this section as well. Docs: https://developers.openai.com/codex (GitHub integration, AGENTS.md).

## Cursor

**Agent / chat reviews:** add a project rule `.cursor/rules/code-review.mdc`:

```markdown
---
description: Code review guidelines derived from this repo's bug-fix history. Use when reviewing code, PRs or diffs.
alwaysApply: false
---
When reviewing code, read @REVIEW.md and apply every guideline whose "Look for" items match the change. Cite guideline IDs.
```

Use `alwaysApply: true` if you want it in every agent session.

**Bugbot (PR review):** Bugbot reads `.cursor/BUGBOT.md` files (root plus per-directory). Add the same instruction there; if Bugbot doesn't follow the reference in your setup, copy REVIEW.md's guideline sections into `BUGBOT.md`. *Unverified in Dec 2026:* the Bugbot docs URL now redirects to a different domain, so confirm the file name in current Cursor docs.

## GitHub Copilot code review

Copilot code review reads `.github/copilot-instructions.md`, path-scoped `.github/instructions/**/*.instructions.md` (with `applyTo:` globs), and `AGENTS.md`. Instructions come from the PR's **head** branch. Add to `.github/copilot-instructions.md`:

```markdown
## Code review
When performing a code review, apply the guidelines in REVIEW.md at the repository root and cite guideline IDs (e.g. TZ-2) in comments.
```

Copilot code review may not open other files on its own. The robust option is a dedicated file, `.github/instructions/review.instructions.md`, containing REVIEW.md's guideline sections:

```markdown
---
applyTo: "**"
---
<paste REVIEW.md categories and guidelines here>
```

GitHub suggests keeping any single instruction file to about 1,000 lines or fewer. Docs: https://docs.github.com/en/copilot/tutorials/customize-code-review

## GitLab Duo Code Review

Duo reads custom review rules from `.gitlab/duo/mr-review-instructions.yaml`. It does not follow links, so put the guideline text in the YAML. Use `fileFilters` to scope categories to the paths where they matter (globs; a leading `!` excludes). Example built from REVIEW.md categories:

```yaml
instructions:
  - name: "TZ — Time zones, UTC mode and DST (from REVIEW.md)"
    fileFilters:
      - "src/**/*.js"
      - "!src/locale/**"
    instructions: |
      TZ-1 Derive offsets from the instant being processed, never from the host's current local zone.
        Look for: getTimezoneOffset() on new Date(); offsets cached at module load; day math in raw ms.
      TZ-2 Carry UTC/offset mode through every code path that builds a new instance.
      Cite the guideline ID in every comment. Full rationale: REVIEW.md.
  - name: "LOC — Locale data contract (from REVIEW.md)"
    fileFilters:
      - "src/locale/**"
    instructions: |
      LOC-1 Every new or changed locale must implement the full locale contract ...
```

Regenerate this YAML whenever REVIEW.md changes (the agent can do it: one entry per category, guideline + "Look for" condensed). Docs: https://docs.gitlab.com/user/gitlab_duo/customize_duo/review_instructions/

## Other agents

| Tool | Where to point at REVIEW.md |
|---|---|
| Gemini CLI | `GEMINI.md`: "When reviewing code, follow REVIEW.md" (Gemini supports `@file` imports in GEMINI.md) |
| Windsurf | `.windsurf/rules/code-review.md` with the same instruction |
| CodeRabbit | `.coderabbit.yaml` → `knowledge_base.code_guidelines.filePatterns: ["REVIEW.md"]`, or `reviews.path_instructions` |
| Any agent reading AGENTS.md (Amp, opencode, Jules, Devin…) | The Codex `AGENTS.md` section above covers them |
| Generic / CI LLM script | Prepend REVIEW.md to the review prompt; ask the model to cite IDs |

---

## Installing this skill

The skill lives at `skills/ai-code-review-instruction-generator/` in the `Jacky97s/skills` collection.

| Agent | Install |
|---|---|
| Claude Code (plugin) | `/plugin marketplace add Jacky97s/skills`, then `/plugin install ai-code-review-instruction-generator@jacky97s-skills` |
| Any agent, via the open `skills` CLI | `npx skills add Jacky97s/skills --skill ai-code-review-instruction-generator` (add `-a claude-code`, `-a codex`, `-a cursor`, … to choose agents) |
| Claude Code (manual) | Copy the folder to `~/.claude/skills/` (personal) or `.claude/skills/` (project) |
| Codex | Copy the folder to `~/.agents/skills/` (user) or `<repo>/.agents/skills/` (project) |
| Cursor / Copilot / Gemini / others with Agent Skills support | Use the `npx skills` command, or copy the folder to that agent's skills directory |
| Agents without skill support (incl. GitLab Duo) | Run the workflow from a skill-capable agent to produce REVIEW.md, then wire REVIEW.md in as above. The scripts also run stand-alone: `python scripts/fetch_commits.py --help`, `filter_fix_commits.py`, `validate_review.py` |
