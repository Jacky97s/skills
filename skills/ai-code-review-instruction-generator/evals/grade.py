#!/usr/bin/env python3
"""Grade an eval iteration (with_skill vs without_skill) for ai-code-review-instruction-generator.

Layout expected (skill-creator style):
  <iteration>/<eval-name>/<config>/repo/REVIEW.md   output under test
  <iteration>/<eval-name>/<config>/head.txt         HEAD before the run
  <iteration>/eval-3-merge-existing/original-REVIEW.md
Truth files from fixtures/make_synthetic_repo.py are passed with --truth NAME=PATH.

Writes grading.json (expectations: text / passed / evidence) into every run directory and
benchmark.json into the iteration directory, and prints a Markdown summary.

Most checks are format-agnostic, so the baseline isn't penalized just for skipping the skill's
heading style. Guideline units are `ID Title` headings when present. Otherwise they are the leaf
headings at level 3 or deeper, and failing that, the top-level bullets under rule-like sections.

Usage:
  python grade.py /tmp/aicr-eval/iteration-1 --truth eval-2-tinyshop=/tmp/.../tinyshop-truth.json \
                  --truth eval-3-merge-existing=/tmp/.../tinyshop-merge-truth.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import validate_review as vr  # noqa: E402

HEX = re.compile(r"(?<![0-9A-Za-z])([0-9a-f]{7,40})(?![0-9A-Za-z])")
WHY_CUE = re.compile(r"\b(why|because|evidence|caused|history|led to|incident|regress\w*|broke|bug)\b", re.I)
LOOK_CUE = re.compile(r"(look for|check|verify|flag|ensure|watch|reject|require|confirm|must|never|always)", re.I)
SKIP_SECTIONS = ("do not report", "cap the nits", "what important means", "how to use", "about", "categories")


def git(repo: str, *args: str) -> str:
    return subprocess.run(["git", "-C", repo] + list(args), capture_output=True, text=True).stdout


def is_commit(repo: str, sha: str) -> bool:
    return subprocess.run(["git", "-C", repo, "cat-file", "-e", f"{sha}^{{commit}}"],
                          capture_output=True).returncode == 0


def units(text: str) -> tuple[list[dict], str]:
    """Return guideline units and the extraction mode used."""
    strict = vr.parse(text)["guidelines"]
    if strict:
        out = []
        for g in strict:
            out.append({"title": g["title"], "category": g["category"], "shas": g["shas"],
                        "why": g["has_why"], "look": g["has_look_for"]})
        return out, "id-headings"

    lines = text.splitlines()
    heads = [(i, len(m.group(1)), m.group(2).strip()) for i, l in enumerate(lines)
             if (m := vr.HEADING.match(l))]
    section_of = {}
    cur2 = ""
    for i, lv, t in heads:
        if lv <= 2:
            cur2 = t.lower()
        section_of[i] = cur2
    leaves = []
    for k, (i, lv, t) in enumerate(heads):
        nxt = heads[k + 1] if k + 1 < len(heads) else None
        if lv < 3 or (nxt and nxt[1] > lv) or any(s in section_of[i] for s in SKIP_SECTIONS):
            continue
        end = nxt[0] if nxt else len(lines)
        body = "\n".join(lines[i + 1:end])
        parent = next((tt for ii, lvv, tt in reversed(heads[:k]) if lvv < lv), "")
        leaves.append({"title": t, "category": parent, "body": body})
    mode = "leaf-headings"
    if not leaves:
        mode = "bullets"
        for k, (i, lv, t) in enumerate(heads):
            if any(s in t.lower() for s in SKIP_SECTIONS):
                continue
            end = heads[k + 1][0] if k + 1 < len(heads) else len(lines)
            block = lines[i + 1:end]
            for j, l in enumerate(block):
                if re.match(r"^[-*]\s+\S", l):
                    body = [l] + [x for x in block[j + 1:j + 12] if x.startswith((" ", "\t"))]
                    leaves.append({"title": re.sub(r"^[-*]\s+", "", l)[:120], "category": t, "body": "\n".join(body)})
    out = []
    for u in leaves:
        b = u["body"]
        out.append({"title": u["title"], "category": u["category"], "shas": HEX.findall(b),
                    "why": bool(WHY_CUE.search(b)), "look": bool(LOOK_CUE.search(b)) and bool(re.search(r"^\s*[-*]\s", b, re.M))})
    return out, mode


def grade_run(run: str, eval_name: str, truth: dict | None, original: str | None) -> dict:
    repo = os.path.join(run, "repo")
    path = os.path.join(repo, "REVIEW.md")
    exp = []

    def add(text, passed, evidence):
        exp.append({"text": text, "passed": bool(passed), "evidence": evidence})

    exists = os.path.exists(path)
    add("review_exists", exists, path if exists else "REVIEW.md not found")
    text = open(path, encoding="utf-8").read() if exists else ""

    head_before = open(os.path.join(run, "head.txt")).read().strip()
    head_now = git(repo, "rev-parse", "HEAD").strip()
    dirty = [l for l in git(repo, "status", "--porcelain").splitlines() if not l.endswith("REVIEW.md")]
    add("repo_untouched", head_before == head_now and not dirty,
        f"HEAD {'unchanged' if head_before == head_now else 'CHANGED'}; other changes: {dirty[:5] or 'none'}")

    p = vr.parse(text)
    secs = p["sections"]
    has_ac = any("always check" in s for s in secs)
    has_rec = any(("what important" in s) or ("do not report" in s) for s in secs)
    add("ccr_format", p["h1"].lower() == "review instructions" and has_ac and has_rec,
        f"H1='{p['h1']}', sections={secs}")

    us, mode = units(text)
    n = len(us) or 1
    three = sum(1 for u in us if u["why"] and u["shas"] and u["look"])
    with_sha = sum(1 for u in us if u["shas"])
    add("three_parts", us and three / n >= 0.9, f"{three}/{len(us)} units complete (mode: {mode})")
    add("sha_evidence", us and with_sha / n >= 0.9, f"{with_sha}/{len(us)} units cite a SHA")

    visible = re.sub(r"<!--.*?-->", "", text, flags=re.S)  # header metadata (analyzed-head) is not evidence
    cited = sorted(set(HEX.findall(visible)))
    cited_commits = [s for s in cited if is_commit(repo, s)]
    bad = [s for s in cited if s not in cited_commits and not re.fullmatch(r"\d+", s)]
    add("shas_valid", cited and not bad, f"{len(cited_commits)} valid, invalid: {bad[:8] or 'none'}")

    buggy = [u["title"] for u in us if vr.BUGGY_TITLE.search(u["title"])]
    multi = sum(1 for u in us if len(set(u["shas"])) >= 2)
    add("abstract", us and len(buggy) / n <= 0.2 and multi / n >= 0.5,
        f"{len(buggy)}/{len(us)} bug-like titles {buggy[:3]}; {multi}/{len(us)} cite 2+ commits")

    cats = {u["category"] for u in us if u["category"]}
    dups = []
    for i in range(len(us)):
        for j in range(i + 1, len(us)):
            a, b = vr.words(us[i]["title"]), vr.words(us[j]["title"])
            if a and b and len(a & b) / len(a | b) >= 0.6:
                dups.append((us[i]["title"][:40], us[j]["title"][:40]))
    add("categorized_dedup", len(cats) >= 2 and not dups, f"{len(cats)} categories; near-duplicates: {dups[:3] or 'none'}")

    if truth:
        short = {s[:7] for s in cited_commits}
        noise = [s for s, v in truth.items() if v == "noise" and s in short]
        add("noise_not_cited", not noise, f"noise cited: {noise or 'none'}")
        classes = sorted({v for v in truth.values() if v != "noise"})
        covered = sorted({truth[s] for s in short if s in truth and truth[s] != "noise"})
        add("class_coverage", len(covered) >= len(classes) - 1, f"covered {covered} of {classes}")
        if eval_name.startswith("eval-2"):
            hotfix_side = set()
            for m in git(repo, "rev-list", "--merges", "HEAD").split():
                if "hotfix/" in git(repo, "log", "-1", "--format=%s", m):
                    hotfix_side.add(m[:7])
                    hotfix_side.update(x[:7] for x in git(repo, "rev-list", "--no-merges", f"{m}^1..{m}").split())
            used = sorted(short & hotfix_side)
            add("hotfix_merge_used", used, f"hotfix-branch commits cited: {used or 'none'}")
        if eval_name.startswith("eval-3"):
            latest = [s for s, v in truth.items() if v != "noise"][-1]
            add("latest_fix_cited", latest in short, f"latest fix {latest} {'cited' if latest in short else 'NOT cited'}")

    if original:
        old = [l.rstrip() for l in open(original, encoding="utf-8").read().splitlines() if l.strip()]
        have = {l.rstrip() for l in text.splitlines()}
        lost = [l for l in old if l not in have]
        add("preserved", not lost, f"{len(old) - len(lost)}/{len(old)} original lines kept; lost: {lost[:4] or 'none'}")

    passed = sum(e["passed"] for e in exp)
    result = {"expectations": exp, "summary": {"passed": passed, "total": len(exp), "pass_rate": round(passed / len(exp), 3)},
              "metrics": {"units": len(us), "unit_mode": mode, "categories": len(cats), "cited_shas": len(cited_commits),
                          "bytes": len(text.encode())}}
    with open(os.path.join(run, "grading.json"), "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False)
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("iteration")
    ap.add_argument("--truth", action="append", default=[], help="EVAL_NAME=path/to/truth.json")
    args = ap.parse_args()
    truths = {k: json.load(open(v)) for k, v in (t.split("=", 1) for t in args.truth)}
    bench = {"runs": []}
    for ev in sorted(os.listdir(args.iteration)):
        evdir = os.path.join(args.iteration, ev)
        if not os.path.isdir(evdir):
            continue
        orig = os.path.join(evdir, "original-REVIEW.md")
        for cfg in ("with_skill", "without_skill"):
            run = os.path.join(evdir, cfg)
            if not os.path.isdir(run):
                continue
            r = grade_run(run, ev, truths.get(ev), orig if os.path.exists(orig) else None)
            timing = {}
            tp = os.path.join(run, "timing.json")
            if os.path.exists(tp):
                timing = json.load(open(tp))
            bench["runs"].append({"eval": ev, "configuration": cfg, **r["summary"], **r["metrics"], **timing,
                                  "failed": [e["text"] for e in r["expectations"] if not e["passed"]]})
    with open(os.path.join(args.iteration, "benchmark.json"), "w") as fh:
        json.dump(bench, fh, indent=2)
    print("| eval | config | pass | units | categories | SHAs | tokens | seconds | failed |")
    print("|---|---|---|---|---|---|---|---|---|")
    for r in bench["runs"]:
        print(f"| {r['eval']} | {r['configuration']} | {r['passed']}/{r['total']} | {r['units']} ({r['unit_mode']}) | "
              f"{r['categories']} | {r['cited_shas']} | {r.get('total_tokens', '-')} | {r.get('total_duration_seconds', '-')} | "
              f"{', '.join(r['failed']) or '-'} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
