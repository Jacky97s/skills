#!/usr/bin/env python3
"""Step 5 of ai-code-review-instruction-generator: check the quality of a generated REVIEW.md.

Checks that can be automated:
  * Claude Code Review layout: `# Review instructions`, `## What Important means here`,
    `## Always check`, `## Do not report` (Anthropic's documented example sections)
  * every guideline (`### ID Title` or `#### ID Title`, ID like `TZ-2`) has three parts:
    a rule (the heading), `**Why:**` with at least one short-SHA citation, and `**Look for:**`
    with at least one bullet
  * IDs are unique and guidelines are grouped under category headings
  * with --repo, every cited SHA resolves to a commit (`git cat-file -e <sha>^{commit}`)
  * heuristics: titles that look like single bug reports (issue numbers, SHAs, "fix ..."),
    near-duplicate titles, single-evidence guidelines
  * Claude Code Review limits: under 150,000 bytes, at most 64 Markdown links (beyond 64 the
    whole REVIEW.md is skipped)

Some things it can't judge, such as whether a guideline is abstract enough or whether two
guidelines would really be checked the same way. The agent still reviews those using the SKILL.md
checklist.

Exit code 0 means no errors (warnings allowed); 1 means errors were found.

Examples:
  python validate_review.py REVIEW.md --repo .
  python validate_review.py REVIEW.md --repo . --json
  python validate_review.py REVIEW.md --repo . --baseline-copy old-REVIEW.md   # merge kept old lines?
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
GUIDELINE = re.compile(r"^(?P<id>[A-Z][A-Z0-9]*-\d+)[\s:.\-—–]+(?P<title>.+)$")
SHA = re.compile(r"`([0-9a-f]{7,40})`")
MD_LINK = re.compile(r"(?<!!)\[[^\]]+\]\(([^)]+)\)")
WHY = re.compile(r"\*\*\s*why\s*:?\s*\*\*", re.I)
LOOK = re.compile(r"\*\*\s*look\s+for\s*:?\s*\*\*", re.I)
BUGGY_TITLE = re.compile(r"(#\d+|\b[0-9a-f]{7,40}\b|^\s*fix(e[sd])?\b|\bbug in\b|\bissue\b)", re.I)
REQUIRED_SECTIONS = ["always check"]
RECOMMENDED_SECTIONS = ["what important means here", "do not report"]
STOP = {"the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "must", "never", "every",
        "be", "is", "are", "not", "any", "all", "that", "it", "its", "from", "at", "by", "as"}


def git_has_commit(repo: str, sha: str) -> bool:
    r = subprocess.run(["git", "-C", repo, "cat-file", "-e", f"{sha}^{{commit}}"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return r.returncode == 0


def parse(text: str) -> dict:
    lines = text.splitlines()
    headings = []  # (line_no, level, title)
    in_code = False
    for i, line in enumerate(lines):
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        m = HEADING.match(line)
        if m:
            headings.append((i, len(m.group(1)), m.group(2).strip()))

    guidelines = []
    for idx, (ln, level, title) in enumerate(headings):
        m = GUIDELINE.match(title)
        if not m or level < 3:
            continue
        end = len(lines)
        for ln2, level2, _ in headings[idx + 1:]:
            if level2 <= level:
                end = ln2
                break
        body = "\n".join(lines[ln + 1:end])
        parent = next((t for l2, lv2, t in reversed(headings[:idx]) if lv2 < level), "")
        look_block = LOOK.split(body, maxsplit=1)
        look_bullets = 0
        if len(look_block) == 2:
            look_bullets = len(re.findall(r"^\s*[-*]\s+\S", look_block[1], re.M))
            inline = look_block[1].split("\n", 1)[0].strip()
            if look_bullets == 0 and len(inline) > 10:
                look_bullets = 1
        why_part = WHY.split(body, maxsplit=1)
        why_text = LOOK.split(why_part[1])[0] if len(why_part) == 2 else ""
        guidelines.append({
            "id": m.group("id"), "title": m.group("title").strip(), "category": parent, "line": ln + 1,
            "has_why": bool(WHY.search(body)), "has_look_for": look_bullets > 0, "look_for_items": look_bullets,
            "shas": SHA.findall(why_text) or SHA.findall(body),
        })
    sections = [t.lower() for _, lv, t in headings if lv == 2]
    return {"headings": headings, "guidelines": guidelines, "sections": sections,
            "h1": next((t for _, lv, t in headings if lv == 1), "")}


def words(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", s.lower()) if w not in STOP and len(w) > 2}


def validate(path: str, repo: str | None, baseline_copy: str | None) -> dict:
    with open(path, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    p = parse(text)
    errors, warnings = [], []
    g = p["guidelines"]

    if p["h1"].lower() != "review instructions":
        warnings.append(f"H1 is '{p['h1']}', Claude Code Review docs use '# Review instructions'")
    for s in REQUIRED_SECTIONS:
        if not any(s in x for x in p["sections"]):
            errors.append(f"missing section '## {s[0].upper() + s[1:]}'")
    for s in RECOMMENDED_SECTIONS:
        if not any(s in x for x in p["sections"]):
            warnings.append(f"missing recommended section '## {s[0].upper() + s[1:]}'")
    if not g:
        errors.append("no guidelines found (expected headings like '#### TZ-1 Rule ...')")

    ids = [x["id"] for x in g]
    for dup in sorted({i for i in ids if ids.count(i) > 1}):
        errors.append(f"duplicate guideline ID {dup}")
    for x in g:
        tag = f"{x['id']} (line {x['line']})"
        if len(x["title"].split()) < 4:
            errors.append(f"{tag}: rule heading too short to be a guideline")
        if not x["has_why"]:
            errors.append(f"{tag}: missing **Why:**")
        if not x["shas"]:
            errors.append(f"{tag}: no short-SHA evidence in backticks")
        elif len(set(x["shas"])) == 1:
            warnings.append(f"{tag}: single evidence commit; keep only if high impact")
        if not x["has_look_for"]:
            errors.append(f"{tag}: missing **Look for:** items")
        if BUGGY_TITLE.search(x["title"]):
            warnings.append(f"{tag}: title looks like a single bug report, not a reusable rule")
        if not x["category"] or x["category"].lower().startswith("always check"):
            warnings.append(f"{tag}: not grouped under a category heading")

    for i in range(len(g)):
        for j in range(i + 1, len(g)):
            a, b = words(g[i]["title"]), words(g[j]["title"])
            if a and b and len(a & b) / len(a | b) >= 0.6:
                warnings.append(f"{g[i]['id']} and {g[j]['id']} look like duplicates; merge them?")

    missing_shas = []
    all_shas = sorted({s for x in g for s in x["shas"]})
    if repo:
        missing_shas = [s for s in all_shas if not git_has_commit(repo, s)]
        for s in missing_shas:
            errors.append(f"cited SHA {s} is not a commit in {repo}")

    size = len(text.encode("utf-8"))
    links = [u for u in MD_LINK.findall(text) if not re.match(r"(https?:|mailto:|#)", u)]
    if size > 150_000:
        errors.append(f"{size} bytes; Claude Code Review skips content beyond 150,000 bytes")
    if len(links) > 64:
        errors.append(f"{len(links)} relative Markdown links; over 64 makes Claude Code Review skip REVIEW.md")

    preserved = None
    if baseline_copy:
        with open(baseline_copy, encoding="utf-8", errors="replace") as fh:
            old = [l.rstrip() for l in fh.read().splitlines() if l.strip() and not l.lstrip().startswith("<!--")]
        new = set(l.rstrip() for l in text.splitlines())
        lost = [l for l in old if l not in new]
        preserved = {"old_lines": len(old), "lost_lines": len(lost), "examples": lost[:5]}
        if lost:
            warnings.append(f"{len(lost)} non-empty lines of the previous REVIEW.md are no longer present verbatim")

    cats = sorted({x["category"] for x in g if x["category"]})
    multi = sum(1 for x in g if len(set(x["shas"])) >= 2)
    return {
        "file": path, "ok": not errors, "errors": errors, "warnings": warnings,
        "stats": {
            "guidelines": len(g), "categories": len(cats), "category_names": cats,
            "three_parts_complete": sum(1 for x in g if x["has_why"] and x["shas"] and x["has_look_for"]),
            "with_sha_evidence": sum(1 for x in g if x["shas"]),
            "with_2plus_shas": multi, "cited_shas": len(all_shas), "missing_shas": len(missing_shas),
            "bytes": size, "relative_links": len(links), "sections": p["sections"],
        },
        "preserved": preserved,
        "guideline_list": [{k: x[k] for k in ("id", "title", "category", "shas", "look_for_items")} for x in g],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("review", nargs="?", default="REVIEW.md")
    ap.add_argument("--repo", help="repository to verify cited SHAs against")
    ap.add_argument("--baseline-copy", help="previous REVIEW.md; report lines lost during a merge")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    args = ap.parse_args(argv)
    if not os.path.exists(args.review):
        raise SystemExit(f"not found: {args.review}")
    r = validate(args.review, args.repo, args.baseline_copy)
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        s = r["stats"]
        print(f"{'OK' if r['ok'] else 'FAIL'}: {s['guidelines']} guidelines in {s['categories']} categories; "
              f"{s['three_parts_complete']}/{s['guidelines']} complete; {s['with_2plus_shas']} with 2+ SHAs; "
              f"{s['cited_shas']} SHAs cited, {s['missing_shas']} missing; {s['bytes']} bytes")
        for e in r["errors"]:
            print(f"  ERROR   {e}")
        for w in r["warnings"]:
            print(f"  warning {w}")
        if r["preserved"]:
            print(f"  merge: {r['preserved']['lost_lines']}/{r['preserved']['old_lines']} previous lines lost")
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
