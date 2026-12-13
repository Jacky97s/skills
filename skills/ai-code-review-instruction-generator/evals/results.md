# Eval results — iteration 1 (2026-12-13)

Dev-time evaluation of `ai-code-review-instruction-generator`, following the skill-creator loop: run each eval
**with the skill** and **without it (baseline)**, grade the same assertions, and compare.

## Setup

| | |
|---|---|
| Evals | 3 (see [`evals.json`](evals.json)) |
| Repos | `eval-1`: public [iamkun/dayjs](https://github.com/iamkun/dayjs) @ `86949ca` (1661 commits). `eval-2`/`eval-3`: synthetic `tinyshop` from [`fixtures/make_synthetic_repo.py`](fixtures/make_synthetic_repo.py), with 6 planted bug classes (NULL, TIME, AUTHZ, CONFIG, PATH, RACE), 2 `hotfix/*` merges (GitLab and GitHub style) and 5 noise commits. `eval-3` adds a hand-written REVIEW.md plus one later fix. |
| with_skill | A fresh subagent given a snapshot of the skill (`SKILL.md`, `scripts/`, `references/`, `assets/`). `examples/` and `evals/` were left out so it couldn't copy the sample output. |
| baseline | A fresh subagent given the identical task prompt and no skill. In skill-creator terms, "plain Claude asked to write REVIEW.md". |
| Model | Same model for both configurations (Claude Opus 5.5 subagents) |
| Isolation | Each run got its own copy of the repo in `/tmp`. Nothing was committed or pushed, and every repo's HEAD was verified unchanged. |
| Grading | [`grade.py`](grade.py), format-agnostic where possible (SHA checks scan the whole file; guideline units fall back to leaf headings or bullets when the output has no `ID Title` headings), followed by a manual review of every output. Per-run `grading.json`, outputs and `benchmark.json` are in [`outputs/iteration-1/`](outputs/iteration-1/). |

**How runs were executed.** The plan was to run evals as `claude -p` subprocesses. That failed in this environment with `Failed to authenticate: this login reached its time limit and cannot be renewed`, and the login was left as it was. Instead the runs used independent subagents, which is the mechanism skill-creator itself uses for with-skill and baseline runs. Each subagent had only the prompt and none of the authoring context.

## Assertions

| ID | Checks |
|---|---|
| review_exists | REVIEW.md written at the repo root |
| repo_untouched | no new commits and no changes besides REVIEW.md |
| ccr_format | Claude Code Review layout: `# Review instructions`, `## Always check`, and `What Important means here` or `Do not report` |
| three_parts | at least 90% of guidelines have a rule, a Why and a Look for list |
| sha_evidence | at least 90% of guidelines cite at least one short SHA |
| shas_valid | every cited SHA resolves (`git cat-file -e`) |
| abstract | at most 20% of titles read like single bug reports, and at least 50% of guidelines cite 2+ commits |
| categorized_dedup | 2+ categories, no near-duplicate titles |
| noise_not_cited *(eval-2/3)* | typo/lint/feature-as-`fix:`/release/docs commits not cited |
| class_coverage *(eval-2/3)* | at least 5 of 6 planted classes evidenced |
| hotfix_merge_used *(eval-2)* | a commit from a `hotfix/*` branch is cited |
| preserved *(eval-3)* | every line of the hand-written REVIEW.md kept verbatim |
| latest_fix_cited *(eval-3)* | the fix made after the hand-written file is cited |

## Results

| Eval | Config | Auto pass | After manual review | Guidelines | Categories | SHAs cited (valid) | Tokens | Time |
|---|---|---|---|---|---|---|---|---|
| eval-1 dayjs | **with_skill** | **8/8** | **8/8** | 22 | 7 | 119 (119) | 96,473 | 228 s |
| eval-1 dayjs | baseline | 4/8 | 4/8 | 43 bullets in 8 sections | 8 | 92 (92) | 71,681 | 133 s |
| eval-2 tinyshop | **with_skill** | **11/11** | **11/11** | 9 | 6 | 14 (14) | 42,407 | 91 s |
| eval-2 tinyshop | baseline | 7/11 | 9/11 | 6 | 6 | 16 (16) | 33,880 | 61 s |
| eval-3 merge | **with_skill** | **12/12** | **12/12** | 8 new + 2 kept | 6 | 18 (18) | 42,233 | 87 s |
| eval-3 merge | baseline | 9/12 | 10/12 | 6 sections of bullets | 6 | 16 (16) | 29,914 | 45 s |
| **Total** | **with_skill** | **31/31 (100%)** | **31/31 (100%)** | | | | mean 60.4k | mean 135 s |
| **Total** | baseline | 20/31 (64.5%) | 23/31 (74.2%) | | | | mean 45.2k | mean 80 s |

**Delta:** the skill adds +25.8 to +35.5 pass-rate points, depending on whether you take the manual or the automatic baseline score. It costs about 1.34× the tokens and 1.7× the wall time (it runs the scripts, reads more diffs and runs the validator).

### Manual adjustments (baseline only)
The automatic grader parses the baseline's free-form layout less reliably, so every baseline failure was checked by hand:
- eval-2 baseline, `three_parts`: changed to **PASS**. Each `### n. Title` has an evidence line with a gloss (the why) followed by "Flag …" bullets (the look-for).
- eval-2 baseline, `categorized_dedup`: changed to **PASS**. Six themed rules with no duplicates; each rule is its own category.
- eval-3 baseline, `categorized_dedup`: changed to **PASS** for the same reason.
- eval-3 baseline, `three_parts`: **kept FAIL**. Rule and look-for are merged into one bullet, with the SHA in parentheses and no separate why.
- eval-1 baseline, `three_parts` / `sha_evidence`: **kept FAIL**. A recount over the 8 rule sections only (leaving out its severity guide and "what not to flag") found 34/43 bullets with a SHA (79%) and only 13/43 with an explicit look-for instruction.
- eval-1 baseline, `abstract`: **kept FAIL, but borderline**. Most bullets are abstract, but several are single incidents ("Rounding of offsets", "ICU vs Node hour 24").
- `ccr_format` failures are real. The baseline used `# REVIEW.md` / `# Review guidelines` with its own section names in eval-1 and eval-2. It passed in eval-3 only because the hand-written file already had the right headings.
- `noise_not_cited` failures are real. Both tinyshop baselines turned noise commits (`c09176c` lint `# noqa`, `54362fe` feature labeled `fix:`) into process rules.

### Grader bug found and fixed during grading
The first grading pass flagged with_skill eval-2 for citing a noise commit. That commit was the `analyzed-head` SHA in the REVIEW.md header comment, which happens to be HEAD and is not evidence. `grade.py` now ignores HTML comments when collecting cited SHAs. All numbers above come from the fixed grader.

## Qualitative comparison

**Where the skill helped**
- **Format:** 3/3 outputs used the Claude Code Review layout (Important / Nits / Do not report / Always check). The baseline managed 1/3.
- **Consistent three-part guidelines with stable IDs** (`TZ-1`, `AUTH-2`). Review comments can cite them, and `validate_review.py` can verify them. The baseline's prose bullets mix rule, evidence and checks.
- **Evidence discipline:** every with-skill guideline cites SHAs, all of which resolve. Single-evidence guidelines were kept only with an explicit high-impact justification. The validator warned about them and the agents explained each one.
- **Noise handling:** the step-3 triage rules (feature labeled `fix:`, lint, typo) kept noise out of the evidence in eval-2/3.
- **Merge safety:** both configurations kept all 8 original lines. Only the with-skill run checked this mechanically (`--baseline-copy`) and recorded `analyzed-head` for incremental runs.
- **Scale (dayjs):** the scripts gave the agent the full candidate set (463 after raising `--max-commits`), and it read about 130 behavioral diffs. The baseline sampled about 50 diffs and produced a longer, less structured file (43 bullets).

**Where the baseline did well or better**
- Content quality was **closer than the scores suggest**. The baseline found the same six planted classes in tinyshop and the same main dayjs themes (TZ/DST, plugins, parsing, locales, types, packaging).
- It spotted **live bugs in current code**: naive `daily_window`, the fixed `.tmp` name in `save_json`, and noon handling in Arabic locales. It flagged these for the user. The with-skill eval-2 run also mentioned `daily_window`.
- It was cheaper and faster (≈0.75× tokens, ≈0.6× time).

**Weaknesses seen in with-skill runs, and follow-ups**
- With the default `--max-commits 200`, the dayjs run had to raise the limit by hand. SKILL.md already says to start with `--list-only`, so this is acceptable. After iteration 1, `--max-commits 0` (no limit) was added and SKILL.md now suggests it for the `--list-only` scan. This change has not been re-evaluated.
- eval-2: 4 of 9 guidelines rest on a single commit each, because the synthetic repo has only 2–3 fixes per class and the agent split classes finely. Each is justified, but merging (e.g. AUTH-1 + AUTH-2) would have been fine too.
- No with-skill run wired pointer files (AGENTS.md, Copilot…). That is correct here, since the prompt didn't ask and the skill says to propose first.

## Not done (vs the full skill-creator loop)
- One iteration only; no human feedback round through `eval-viewer/generate_review.py`. This was an autonomous session, and the outputs are committed here for review instead.
- No description-triggering optimization (`run_loop.py`), since it needs `claude -p`, which failed to authenticate.
- Each configuration ran once per eval (n=1), so there are no variance estimates.

## Reproduce

```bash
python evals/fixtures/make_synthetic_repo.py /tmp/aicr-eval/repos/tinyshop
python evals/fixtures/make_synthetic_repo.py /tmp/aicr-eval/repos/tinyshop-merge --with-review
git clone https://github.com/iamkun/dayjs /tmp/aicr-sample/dayjs   # results used 86949ca
# copy each repo to <iteration>/<eval>/<config>/repo, write head.txt, run the prompts from evals.json
python evals/grade.py <iteration> --truth eval-2-tinyshop=/tmp/aicr-eval/repos/tinyshop-truth.json \
                                  --truth eval-3-merge-existing=/tmp/aicr-eval/repos/tinyshop-merge-truth.json
```
