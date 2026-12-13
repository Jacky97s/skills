# Skills

Agent skills by [Jacky97s](https://github.com/Jacky97s) for engineering and QA work. Each skill is a folder with a
`SKILL.md` that follows the open [Agent Skills](https://agentskills.io) format, so it works in Claude Code, Codex,
Cursor, GitHub Copilot, Gemini CLI and any other agent that reads `SKILL.md`.

## Skills

| Skill | What it does |
|---|---|
| [`ai-code-review-instruction-generator`](skills/ai-code-review-instruction-generator) | Mines a repo's `fix:` / hotfix / bugfix / revert commits and `hotfix/*` merges, then writes or merges a `REVIEW.md` of evidence-backed review guidelines for AI reviewers. Works on GitHub or GitLab using plain git. [Example output](skills/ai-code-review-instruction-generator/examples/dayjs-REVIEW.md) |

## Install

Pick **one** method per agent. Installing the same skill through two methods loads it twice.

<details open>
<summary><strong>Claude Code</strong> (plugin marketplace)</summary>

```text
/plugin marketplace add Jacky97s/skills
/plugin install ai-code-review-instruction-generator@jacky97s-skills
```

Each skill is its own plugin, so you install only the ones you want. Update with `/plugin marketplace update jacky97s-skills`.

</details>

<details>
<summary><strong>Any agent</strong> via the <code>skills</code> CLI (Claude Code, Codex, Cursor, Copilot, Gemini CLI, opencode, …)</summary>

```bash
npx skills add Jacky97s/skills                                                # choose interactively
npx skills add Jacky97s/skills --skill ai-code-review-instruction-generator  # one skill
npx skills add Jacky97s/skills --skill '*' -a claude-code -a codex -g         # all skills, chosen agents, user-level
```

Update with `npx skills update`.

</details>

<details>
<summary><strong>Manual copy</strong></summary>

```bash
git clone https://github.com/Jacky97s/skills.git
# Claude Code: personal or project scope
cp -r skills/skills/ai-code-review-instruction-generator ~/.claude/skills/
cp -r skills/skills/ai-code-review-instruction-generator <repo>/.claude/skills/
# Codex: user or project scope
cp -r skills/skills/ai-code-review-instruction-generator ~/.agents/skills/
cp -r skills/skills/ai-code-review-instruction-generator <repo>/.agents/skills/
```

Other agents: copy the folder into that agent's skills directory.

</details>

Some tools, such as GitLab Duo, don't load skills. For those, each skill's README explains how to use what the skill produces. For example, `REVIEW.md` can be wired into Duo's `.gitlab/duo/mr-review-instructions.yaml`.

## Repository layout

```
.claude-plugin/marketplace.json   Claude Code marketplace, one plugin per skill
skills/<skill-name>/
  SKILL.md                        required: YAML frontmatter (name, description) + instructions
  scripts/  references/  assets/  optional bundled resources
  examples/  evals/               sample outputs and test prompts
  README.md  LICENSE
```

### Adding a skill

1. Create `skills/<kebab-case-name>/SKILL.md`. `name` must match the folder name, and `description` says what the skill does and when to use it.
2. Add a plugin entry to `.claude-plugin/marketplace.json` with `"skills": ["./skills/<name>"]`.
3. Add a row to the table above.
4. Validate with `claude plugin validate .` and `npx skills add . --list`.

## 繁體中文簡介

這是 Jacky97s 的 Agent Skills 合集。每個 skill 放在 `skills/<名稱>/`，遵循開放的 Agent Skills 格式（`SKILL.md` + YAML frontmatter），Claude Code、Codex、Cursor、GitHub Copilot、Gemini CLI 等都能使用。

- Claude Code：`/plugin marketplace add Jacky97s/skills`，再 `/plugin install <skill>@jacky97s-skills`
- 其他 agent：`npx skills add Jacky97s/skills --skill <skill>`
- 手動：把 `skills/<skill>` 資料夾複製到各 agent 的 skills 目錄

目前收錄 `ai-code-review-instruction-generator`：分析 git 修 bug 歷史，產生或更新可供 AI code review 遵守的 `REVIEW.md` 審查準則。

## License

[MIT](LICENSE) © Jacky97s
