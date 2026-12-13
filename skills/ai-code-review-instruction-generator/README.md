# ai-code-review-instruction-generator

An [Agent Skill](https://agentskills.io) that mines a repository's **bug-fix history** and turns it into a
`REVIEW.md`: short, evidence-backed code review guidelines that AI reviewers (Claude Code, Codex, Cursor,
GitHub Copilot, GitLab Duo, …) follow, so the same *class* of bug doesn't ship twice.

- Finds fix commits from `fix:` / `fix(scope):` messages, the words hotfix / bugfix / revert, and `hotfix/*` / `bugfix/*` branch merges (GitHub, GitLab and plain-git merge formats).
- Reads messages and diffs, labels root causes (null/boundary handling, time zones, missing permission checks, config/code drift, cross-platform paths, races, …).
- Abstracts them into deduplicated, categorized guidelines. Each one has the **rule**, **why** (with short-SHA evidence) and **what to look for** in a diff.
- Creates `REVIEW.md` or **merges** into an existing one without dropping anything.
- Uses only `git`. No GitHub/GitLab API, works on any host and on Windows, macOS and Linux.

## Example output

[`examples/dayjs-REVIEW.md`](examples/dayjs-REVIEW.md) was generated from [iamkun/dayjs](https://github.com/iamkun/dayjs): 405 fix candidates became 20 guidelines in 8 categories (time zones/DST, calendar boundaries, invalid input, plugin composition, parsing/format, locale contract, types/packaging, fix-of-a-fix regressions).

## Install

See the [collection README](../../README.md#install) for all options. Quick ones:

```bash
# Claude Code plugin
/plugin marketplace add Jacky97s/skills
/plugin install ai-code-review-instruction-generator@jacky97s-skills

# Any agent (Claude Code, Codex, Cursor, Copilot, Gemini CLI, …)
npx skills add Jacky97s/skills --skill ai-code-review-instruction-generator
```

## Use

Ask your agent, in the repo you want to analyze:

> Generate a REVIEW.md of code review guidelines from this repo's fix history.

> Update REVIEW.md with lessons from fixes since the last analysis.

> Wire REVIEW.md into our Copilot and GitLab Duo reviews.

How to make each review tool read REVIEW.md: [`references/agent-integration.md`](references/agent-integration.md).

### Helper script (stand-alone)

```bash
python scripts/collect_fix_commits.py --repo /path/to/repo --list-only           # quick scan
python scripts/collect_fix_commits.py --repo /path/to/repo -o fixes.json         # with diffs
python scripts/collect_fix_commits.py --repo . --since-ref <sha> --skip-shas-from REVIEW.md   # incremental
python scripts/collect_fix_commits.py --help
```

Python 3.8+, standard library only, read-only on the target repo.

## Layout

```
SKILL.md                     workflow the agent follows
scripts/collect_fix_commits.py   candidate + diff collector (git only)
references/taxonomy.md       root-cause vocabulary with diff signals
references/agent-integration.md  Claude Code / Codex / Cursor / Copilot / Duo wiring + install
assets/REVIEW.template.md    REVIEW.md structure
examples/dayjs-REVIEW.md     sample output
evals/evals.json             test prompts (skill-creator format)
agents/openai.yaml           Codex UI metadata
```

---

## 繁體中文簡介

這個 Agent Skill 會分析 repo 的 git 歷史，找出修 bug 的 commit：`fix:`、hotfix、bugfix、revert，以及 `hotfix/*` 分支的合併。接著閱讀 diff 與 commit message，歸納出高階的問題類型，例如漏處理 null 或邊界值、時區、權限檢查遺漏、設定與程式不一致、跨平台路徑、競態等，最後產生或增量更新 repo 根目錄的 `REVIEW.md`。

重點是把問題抽象成**可重複使用的審查準則**，不是逐筆列 bug，也不是寫測試案例。每條準則包含三部分：準則本身、為什麼要檢查（引用 commit 短 SHA 當證據）、review 時要看什麼。準則會去重並依類別整理。

只用 git，GitHub 與 GitLab 的 repo 都適用。`references/agent-integration.md` 說明 Claude Code、Codex（AGENTS.md）、Cursor、GitHub Copilot、GitLab Duo 各自怎麼讀到 `REVIEW.md`。

## License

MIT, see [LICENSE](../../LICENSE).
