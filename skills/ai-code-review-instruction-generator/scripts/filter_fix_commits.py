#!/usr/bin/env python3
"""Step 2 of ai-code-review-instruction-generator: filter fix/hotfix commits and attach diffs.

Reads the JSON that fetch_commits.py wrote and keeps commits that match any of these:
  fix-prefix   conventional `fix:` / `fix(scope):` / `fix!:` (also `[tag] fix:`)
  fix-verb     subject starting with Fix / Fixes / Fixed / Fixing
  hotfix       "hotfix" / "hot-fix" anywhere in the message
  bugfix       "bugfix" / "bug fix" anywhere in the message
  revert       revert / reverts / reverted (incl. git's `Revert "..."`)
  hotfix-merge a merge whose message names a hotfix/*, hotfixes/* or bugfix/* branch
               (GitHub "Merge pull request #N from u/hotfix/x", GitLab
               "Merge branch 'hotfix/x' into 'main'", plain "Merge branch 'hotfix/x'")
  merged-via   non-merge commits brought in by such a hotfix merge
  extra:<re>   anything matching --extra-pattern

Release, version-bump and changelog commits are dropped by default because their bodies quote
"Bug Fixes". Ordinary merges are dropped too. Diffs leave out lockfiles, vendored code, binaries
and build output.

Examples:
  python filter_fix_commits.py --commits commits.json --repo . --list-only
  python filter_fix_commits.py --commits commits.json --repo . --max-commits 150 -o fixes.json
  python filter_fix_commits.py --commits commits.json --repo . --skip-shas-from REVIEW.md --format md
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_commits import git_log, run_git, write_json  # noqa: E402

MESSAGE_PATTERNS = [
    ("fix-prefix", re.compile(r"^\s*(?:\[[^\]]*\]\s*)?fix(?:\([^)]*\))?!?\s*:", re.I | re.M)),
    ("fix-verb", re.compile(r"\A\s*(?:\[[^\]]*\]\s*)?fix(?:e[sd]|ing)?\b(?!\s*\()(?!:)", re.I)),
    ("hotfix", re.compile(r"hot[\s_-]?fix", re.I)),
    ("bugfix", re.compile(r"bug[\s_-]?fix", re.I)),
    ("revert", re.compile(r"\brevert(?:s|ed|ing)?\b", re.I)),
]

HOTFIX_BRANCH = r"(?:hotfix(?:es)?|bugfix)/[^\s'\"`]+"
MERGE_PATTERNS = [
    re.compile(r"Merge (?:remote-tracking )?branch '(?:[^'/]+/)?(" + HOTFIX_BRANCH + r")'", re.I),
    re.compile(r"Merge pull request #\d+ from [^\s/]+/(" + HOTFIX_BRANCH + r")", re.I),
    re.compile(r"Merge (?:branch|request) [\"'`]?(" + HOTFIX_BRANCH + r")", re.I),
    re.compile(r"\bfrom\s+(" + HOTFIX_BRANCH + r")", re.I),
]

RELEASE_SUBJECT = re.compile(
    r"^\s*(?:chore\(release\)|release[:\s]|bump(?:ed)? version|v?\d+\.\d+\.\d+(?:[-+.\w]*)?\s*$|"
    r"prepare (?:for )?release|update changelog|changelog)", re.I)

DEFAULT_EXCLUDES = [
    "*.lock", "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "Cargo.lock",
    "go.sum", "composer.lock", "Gemfile.lock", "*.min.js", "*.min.css", "*.map", "*.snap",
    "*.svg", "*.png", "*.jpg", "*.jpeg", "*.gif", "*.ico", "*.pdf", "vendor/*", "node_modules/*",
    "dist/*", "build/*", "CHANGELOG*", "*.generated.*",
]

SHA_IN_TEXT = re.compile(r"(?<![0-9a-fA-F])[0-9a-f]{7,40}(?![0-9a-fA-F])")


def match_message(text: str, extra: list[re.Pattern]) -> list[str]:
    reasons = [name for name, pat in MESSAGE_PATTERNS if pat.search(text)]
    if "fix-prefix" in reasons and "fix-verb" in reasons:
        reasons.remove("fix-verb")
    return reasons + [f"extra:{p.pattern}" for p in extra if p.search(text)]


def hotfix_branch_of(text: str) -> str | None:
    for pat in MERGE_PATTERNS:
        m = pat.search(text)
        if m:
            return m.group(1)
    return None


def path_excluded(path: str, globs: list[str]) -> bool:
    base = path.rsplit("/", 1)[-1]
    return any(fnmatch.fnmatch(path, g) or fnmatch.fnmatch(base, g) for g in globs)


def collect_diff(repo: str, c: dict, excludes: list[str], max_lines: int, max_file_lines: int) -> dict:
    """Stat + truncated patch. Merges are diffed against their first parent."""
    merge = len(c.get("parents", [])) > 1
    if merge:
        rng = [c["parents"][0], c["sha"]]
        numstat = run_git(repo, ["diff", "--numstat", "-M"] + rng, check=False)
    else:
        numstat = run_git(repo, ["show", "--format=", "--numstat", "-M", c["sha"]], check=False)

    files, kept = [], []
    for line in numstat.splitlines():
        cols = line.split("\t")
        if len(cols) < 3:
            continue
        add, dele, path = cols[0], cols[1], cols[-1]
        if " => " in path:
            path = re.sub(r"\{[^}]*? => ([^}]*)\}", r"\1", path).split(" => ")[-1]
        excluded = path_excluded(path, excludes)
        files.append({"path": path, "added": add, "deleted": dele, "excluded": excluded})
        if not excluded:
            kept.append(path)

    patch, truncated = "", False
    if kept and max_lines > 0:
        if merge:
            raw = run_git(repo, ["diff", "-M", "-U3"] + rng + ["--"] + kept, check=False)
        else:
            raw = run_git(repo, ["show", "--format=", "-M", "-U3", c["sha"], "--"] + kept, check=False)
        out, file_lines, total = [], 0, 0
        for line in raw.splitlines():
            if line.startswith("diff --git"):
                file_lines = 0
            file_lines += 1
            if file_lines > max_file_lines:
                if file_lines == max_file_lines + 1:
                    out.append("... [file diff truncated]")
                    truncated = True
                continue
            out.append(line)
            total += 1
            if total >= max_lines:
                out.append("... [commit diff truncated]")
                truncated = True
                break
        patch = "\n".join(out)
    return {"files": files, "patch": patch, "truncated": truncated}


def load_skip_shas(path: str) -> set[str]:
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return {m.lower() for m in SHA_IN_TEXT.findall(fh.read())}
    except FileNotFoundError:
        return set()


def select(repo: str, commits: list[dict], extra: list[re.Pattern], include_release: bool) -> dict[str, dict]:
    by_sha = {c["sha"]: c for c in commits}
    found: dict[str, dict] = {}

    def add(c: dict, reason: str) -> None:
        entry = found.setdefault(c["sha"], dict(c, reasons=[]))
        if reason not in entry["reasons"]:
            entry["reasons"].append(reason)

    for c in commits:
        text = c["subject"] + "\n" + c["body"]
        is_merge = len(c["parents"]) > 1
        branch = hotfix_branch_of(text) if is_merge else None
        if branch:
            add(c, f"hotfix-merge:{branch}")
            side = run_git(repo, ["rev-list", "--no-merges", f"{c['parents'][0]}..{c['sha']}"], check=False).split()
            for sha in side[:50]:
                child = by_sha.get(sha) or next(iter(git_log(repo, ["-1", sha])), None)
                if child:
                    add(child, f"merged-via:{c['short']}")
            continue
        if is_merge:
            continue
        if not include_release and RELEASE_SUBJECT.search(c["subject"]):
            continue
        for r in match_message(text, extra):
            add(c, r)
    return found


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--commits", required=True, help="JSON written by fetch_commits.py")
    ap.add_argument("--repo", help="repository path (default: repo_path recorded in --commits)")
    ap.add_argument("--max-commits", type=int, default=200, help="cap on candidates returned, newest first (default 200; 0 = no limit)")
    ap.add_argument("--skip-shas-from", help="file (e.g. existing REVIEW.md) whose cited SHAs are skipped")
    ap.add_argument("--include-release", action="store_true", help="keep release/version-bump/changelog commits")
    ap.add_argument("--extra-pattern", action="append", default=[], help="extra regex matched against the message")
    ap.add_argument("--exclude", action="append", default=[], help="extra path glob to omit from diffs")
    ap.add_argument("--no-default-excludes", action="store_true", help="keep lockfiles/vendor/binaries in diffs")
    ap.add_argument("--max-diff-lines", type=int, default=250, help="max patch lines per commit (default 250)")
    ap.add_argument("--max-file-lines", type=int, default=120, help="max patch lines per file (default 120)")
    ap.add_argument("--list-only", action="store_true", help="no diffs; just list candidates and stats")
    ap.add_argument("--format", choices=["json", "md"], default="json")
    ap.add_argument("--output", "-o", help="write here instead of stdout")
    args = ap.parse_args(argv)

    with open(args.commits, encoding="utf-8") as fh:
        data = json.load(fh)
    repo = os.path.abspath(args.repo or data.get("repo_path") or ".")
    commits = data["commits"]
    extra = [re.compile(p, re.I) for p in args.extra_pattern]
    excludes = ([] if args.no_default_excludes else list(DEFAULT_EXCLUDES)) + args.exclude
    skip = load_skip_shas(args.skip_shas_from) if args.skip_shas_from else set()

    found = select(repo, commits, extra, args.include_release)
    order = [c["sha"] for c in commits if c["sha"] in found]
    order += [s for s in found if s not in set(order)]
    result, skipped = [], 0
    for sha in order:
        if skip and any(sha.startswith(s) for s in skip):
            skipped += 1
            continue
        result.append(found[sha])
        if args.max_commits and len(result) >= args.max_commits:
            break

    hot: Counter = Counter()
    for c in result:
        if not args.list_only:
            c["diff"] = collect_diff(repo, c, excludes, args.max_diff_lines, args.max_file_lines)
            for f in c["diff"]["files"]:
                if not f["excluded"]:
                    hot["/".join(f["path"].split("/")[:2])] += 1
    for c in result:
        c.pop("parents", None)

    report = {
        "repo": data.get("repo"), "head": data.get("head"), "range": data.get("range"),
        "scanned_commits": len(commits), "candidates": len(result),
        "skipped_already_cited": skipped, "capped": len(found) - skipped > len(result),
        "reason_counts": dict(Counter(r.split(":")[0] for c in result for r in c["reasons"])),
        "hot_paths": hot.most_common(15), "commits": result,
    }
    if args.format == "json":
        write_json(report, args.output)
    else:
        text = to_markdown(report)
        if args.output:
            with open(args.output, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
        else:
            if hasattr(sys.stdout, "reconfigure"):
                sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            print(text)
    if args.output:
        print(f"kept {report['candidates']} fix candidates of {report['scanned_commits']} commits -> {args.output}",
              file=sys.stderr)
    return 0


def to_markdown(r: dict) -> str:
    lines = [
        f"# Fix-commit candidates: {r['repo']}", "",
        f"- HEAD: `{(r['head'] or '')[:12]}`  scanned: {r['scanned_commits']}  candidates: {r['candidates']}"
        f"  skipped (already cited): {r['skipped_already_cited']}  capped: {r['capped']}",
        f"- reasons: {', '.join(f'{k}={v}' for k, v in sorted(r['reason_counts'].items()))}",
    ]
    if r["hot_paths"]:
        lines.append("- hot paths: " + ", ".join(f"`{p}` ({n})" for p, n in r["hot_paths"]))
    lines.append("")
    for c in r["commits"]:
        lines += [f"## `{c['short']}` {c['subject']}", f"_{c['date'][:10]} · {', '.join(c['reasons'])}_"]
        if c["body"]:
            lines += ["", "> " + c["body"].replace("\n", "\n> ")]
        d = c.get("diff")
        if d:
            lines += ["", "Files: " + "; ".join(
                f"{f['path']} (+{f['added']}/-{f['deleted']}){' [skipped]' if f['excluded'] else ''}" for f in d["files"])]
            if d["patch"]:
                lines += ["", "```diff", d["patch"], "```"]
        lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())
