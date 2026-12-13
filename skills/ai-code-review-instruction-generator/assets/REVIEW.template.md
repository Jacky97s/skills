<!--
generated-by: ai-code-review-instruction-generator
analyzed-head: <full sha of HEAD at analysis time>
analyzed-at: <YYYY-MM-DD>
fix-commits-reviewed: <n>   guidelines: <n>   categories: <n>
Incremental update: collect_fix_commits.py --since-ref <analyzed-head> --skip-shas-from REVIEW.md
-->

# Code Review Guidelines

These guidelines are distilled from this repository's own bug-fix history. Each one describes a
class of mistake that has actually shipped here, the commits that prove it, and what to check in a
diff so it doesn't happen again.

**For AI and human reviewers:**
- Apply every guideline whose "Look for" items match the change under review.
- When you flag an issue, cite the guideline ID (e.g. `TIME-2`) so authors can read the rationale.
- These are additions to — not replacements for — general correctness, security and readability review.
- Evidence SHAs are short commit hashes in this repo: `git show <sha>` for the original fix.

## Categories

| ID prefix | Category | Guidelines |
|---|---|---|
| `<PFX>` | <Category name> | <n> |

---

## <PFX> — <Category name>

<One sentence: why this category matters in this codebase.>

### <PFX>-1 <Guideline stated as an imperative sentence>
- **Why:** <Failure mode and its impact, generalized>. Evidence: `<sha>` (<few-word gloss>), `<sha>` (<gloss>).
- **Look for:**
  - <Concrete, diff-oriented check naming code shapes / APIs / file areas in this repo>
  - <Another check>

---

<!-- Human-maintained sections below are preserved across regenerations. -->
