# ai-code-review-instruction-generator

An [Agent Skill](https://agentskills.io) that mines a repository's **bug-fix history** and turns it into a
`REVIEW.md` in [Claude Code Review](https://code.claude.com/docs/en/code-review-customize) format.
The result is short, evidence-backed review instructions that AI reviewers follow so the same *class* of bug
doesn't ship twice. Codex, Cursor, GitHub Copilot and GitLab Duo can use them too through small pointer files.

Only `git` is used, with no GitHub/GitLab API, so it works on any host and on Windows, macOS and Linux.

## The five-step workflow (what the agent runs each time)

| Step | What happens | How |
|---|---|---|
| 1. Fetch commits | Dump commits in range: sha, parents, author, date, message | `scripts/fetch_commits.py` |
| 2. Filter fix/hotfix commits | Keep commits matching `fix:` / `fix(scope):` prefixes, Fix… subjects, hotfix / bugfix / revert keywords, `hotfix/*` / `bugfix/*` merges (GitHub, GitLab and plain-git formats) and the commits those merges brought in. Drop release and changelog commits, then attach trimmed diffs. | `scripts/filter_fix_commits.py` |
| 3. Read diffs, name the problems | The agent reads each diff, drops noise (typo/lint fixes, features labeled `fix:`), and labels the root cause (null/boundary, time zones, authorization, config drift, cross-platform paths, races, …) | agent + `references/taxonomy.md` |
| 4. Summarize into REVIEW.md | Abstract the root causes into deduplicated, categorized guidelines, then write a new REVIEW.md or merge into the existing one without dropping content. Each guideline has **rule**, **Why** with short-SHA evidence, and **Look for**. | agent + `assets/REVIEW.template.md` |
| 5. Eval (self-check) | Check the Claude Code Review layout, that all three parts are present, that every SHA resolves (`git cat-file`), unique IDs, categories, duplicate/bug-like titles, the size and link limits, and in merge mode that no lines were lost. Follow with a manual checklist. | `scripts/validate_review.py` |

### REVIEW.md format

The output follows Anthropic's documented REVIEW.md example (`# Review instructions`, `## What Important means here`,
`## Cap the nits`, `## Do not report`, `## Always check`). The mined guidelines go under **Always check**:

```markdown
## Always check
### TZ — Time zones, UTC mode and DST
#### TZ-1 Derive offsets from the instant being processed, never from the host's current local zone
- **Why:** Offsets taken from `new Date()` are only right for "now" on this machine. Evidence: `e27ee80` (…), `27d1c50` (…).
- **Look for:**
  - `getTimezoneOffset()` on a fresh `new Date()` instead of the instance
```

References used for the format:
- https://code.claude.com/docs/en/code-review
- https://code.claude.com/docs/en/code-review-customize (REVIEW.md, example, limits)
- https://code.claude.com/docs/en/code-review-pull-requests (severity markers: Important / Nit / Pre-existing)

## Example output

[`examples/dayjs-REVIEW.md`](examples/dayjs-REVIEW.md) comes from [iamkun/dayjs](https://github.com/iamkun/dayjs): 1661 commits scanned and 405 fix candidates, producing **20 guidelines in 8 categories** with 89 cited SHAs, all verified.

## Evaluation

The skill was developed with the skill-creator eval loop. Each eval ran with the skill and without it (baseline) on a public repo and on a synthetic repo with planted bug classes. See [`evals/results.md`](evals/results.md) for the comparison and [`evals/evals.json`](evals/evals.json) for the prompts and assertions.

## Install

See the [collection README](../../README.md#install). Quick options:

```bash
# Claude Code plugin
/plugin marketplace add Jacky97s/skills
/plugin install ai-code-review-instruction-generator@jacky97s-skills

# Any agent (Claude Code, Codex, Cursor, Copilot, Gemini CLI, …)
npx skills add Jacky97s/skills --skill ai-code-review-instruction-generator
```

Making each review tool read REVIEW.md (Claude Code, Codex AGENTS.md, Cursor, Copilot, GitLab Duo): [`references/agent-integration.md`](references/agent-integration.md).

## Use

> Generate a REVIEW.md for Claude Code Review from this repo's fix history.

> Update REVIEW.md with lessons from fixes since the last analysis.

> Wire REVIEW.md into our Copilot and GitLab Duo reviews.

The scripts also work stand-alone (Python 3.8+, standard library only, read-only on the repo):

```bash
python scripts/fetch_commits.py --repo /path/to/repo -o /tmp/commits.json
python scripts/filter_fix_commits.py --commits /tmp/commits.json --list-only
python scripts/filter_fix_commits.py --commits /tmp/commits.json --max-commits 150 --format md -o /tmp/fixes.md
python scripts/validate_review.py /path/to/repo/REVIEW.md --repo /path/to/repo
```

Incremental run: `fetch_commits.py --since-ref <analyzed-head from REVIEW.md>`, then `filter_fix_commits.py --skip-shas-from REVIEW.md`.

## Layout

```
SKILL.md                          five-step workflow the agent follows
scripts/fetch_commits.py          step 1
scripts/filter_fix_commits.py     step 2
scripts/validate_review.py        step 5
references/taxonomy.md            root-cause vocabulary with diff signals (step 3)
references/agent-integration.md   Claude Code / Codex / Cursor / Copilot / Duo wiring + install
assets/REVIEW.template.md         Claude Code Review REVIEW.md template (step 4)
examples/dayjs-REVIEW.md          sample output
evals/                            evals.json, grade.py, fixtures/, results.md (dev-time evals)
agents/openai.yaml                Codex UI metadata
```

---

## 繁體中文簡介

這個 Agent Skill 分析 repo 的 git 修 bug 歷史，產生或增量更新 repo 根目錄的 `REVIEW.md`。格式採用 Anthropic Claude Code Review 的 REVIEW.md 格式，內容是 AI code review 要遵守的審查準則。每次執行時，agent 照下面五個步驟跑：

1. **取得 commits**：執行 `scripts/fetch_commits.py`。
2. **篩出 fix / hotfix commits**：執行 `scripts/filter_fix_commits.py`。依 `fix:` 前綴、hotfix / bugfix / revert 關鍵字，以及 `hotfix/*` 分支的合併來過濾，並排除 release commit。
3. **看 diff、整理問題**：逐一閱讀 diff，剔除雜訊（typo、lint、標成 `fix:` 的新功能），標出根因，例如漏處理 null 或邊界值、時區、權限檢查遺漏、設定與程式不一致、跨平台路徑、競態。
4. **總結成 REVIEW.md**：抽象成可重複使用、已去重分類的準則，放在 `## Always check` 底下。每條準則包含三部分：準則本身、為什麼要檢查（引用 commit 短 SHA 當證據）、review 時要看什麼。若 REVIEW.md 已存在，就合併進去並保留既有內容。
5. **eval 自我檢查**：執行 `scripts/validate_review.py`，檢查格式、三部分是否齊全、SHA 能否用 `git cat-file` 驗證存在、是否去重與分類、大小限制，再加上人工檢查清單。

只用 git，GitHub 與 GitLab 的 repo 都適用。開發時的 eval（有 skill 與 baseline 的比較）結果見 `evals/results.md`。

## License

MIT, see [LICENSE](LICENSE).
