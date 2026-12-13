#!/usr/bin/env python3
"""Collect bug-fix candidate commits (and their diffs) from a git repository.

Part of the `ai-code-review-instruction-generator` Agent Skill.

Only plain `git` is used -- no GitHub/GitLab API -- so it works for any
hosting platform and on Windows, macOS and Linux. Python 3.8+, standard
library only. The script is read-only: it never writes to the repository.

A commit is a candidate when ANY of these match:
  * message  : conventional `fix:` / `fix(scope):` / `fix!:`, or the words
               hotfix, bugfix, "bug fix", revert (case-insensitive)
  * merge    : a merge commit whose message names a `hotfix/*` (or
               `hotfixes/*`, `bugfix/*`) source branch, e.g.
               "Merge branch 'hotfix/x'", "Merge pull request #12 from u/hotfix/x",
               "Merge branch 'hotfix/x' into 'main'" (GitLab)
  * merged   : a non-merge commit brought in by such a hotfix merge
  * --extra-pattern regexes supplied by the user

Examples:
  python collect_fix_commits.py --repo . --max-commits 150 --output fixes.json
  python collect_fix_commits.py --repo ../app --since 2024-01-01 --format md
  python collect_fix_commits.py --repo . --since-ref 1a2b3c4 --skip-shas-from REVIEW.md
  python collect_fix_commits.py --repo . --list-only            # no diffs, quick scan
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone

FIELD = "\x1f"
RECORD = "\x1e"

MESSAGE_PATTERNS = [
    ("fix-prefix", re.compile(r"^\s*(?:\[[^\]]*\]\s*)?fix(?:\([^)]*\))?!?\s*:", re.I | re.M)),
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

# Files whose diffs rarely teach anything about bug classes.
DEFAULT_EXCLUDES = [
    "*.lock", "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock",
    "Cargo.lock", "go.sum", "composer.lock", "Gemfile.lock", "*.min.js", "*.min.css",
    "*.map", "*.snap", "*.svg", "*.png", "*.jpg", "*.jpeg", "*.gif", "*.ico", "*.pdf",
    "vendor/*", "node_modules/*", "dist/*", "build/*", "CHANGELOG*", "*.generated.*",
]

# Release/changelog commits quote "Bug Fixes" sections; they carry no diff worth learning from.
RELEASE_SUBJECT = re.compile(
    r"^\s*(?:chore\(release\)|release[:\s]|bump(?:ed)? version|v?\d+\.\d+\.\d+(?:[-+.\w]*)?\s*$|"
    r"prepare (?:for )?release|update changelog|changelog)", re.I)

SHA_IN_TEXT = re.compile(r"(?<![0-9a-fA-F])[0-9a-f]{7,40}(?![0-9a-fA-F])")


def run_git(repo: str, args: list[str], check: bool = True) -> str:
    cmd = ["git", "-C", repo, "-c", "core.quotepath=off", "-c", "color.ui=never"] + args
    env = dict(os.environ, LC_ALL="C", GIT_PAGER="cat", PAGER="cat")
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    out = proc.stdout.decode("utf-8", errors="replace")
    if check and proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise SystemExit(f"git {' '.join(args[:3])} ... failed: {err}")
    return out


def parse_log(raw: str) -> list[dict]:
    commits = []
    for rec in raw.split(RECORD):
        rec = rec.strip("\n")
        if not rec:
            continue
        parts = rec.split(FIELD)
        if len(parts) < 7:
            continue
        sha, short, parents, author, date, subject, body = parts[:7]
        commits.append({
            "sha": sha.strip(),
            "short": short.strip(),
            "parents": parents.split(),
            "author": author,
            "date": date,
            "subject": subject,
            "body": body.strip(),
        })
    return commits


LOG_FORMAT = FIELD.join(["%H", "%h", "%P", "%an", "%aI", "%s", "%b"]) + RECORD


def git_log(repo: str, rev_args: list[str], extra: list[str]) -> list[dict]:
    raw = run_git(repo, ["log", f"--format={LOG_FORMAT}"] + extra + rev_args)
    return parse_log(raw)


def match_message(text: str, extra: list[re.Pattern]) -> list[str]:
    reasons = [name for name, pat in MESSAGE_PATTERNS if pat.search(text)]
    reasons += [f"extra:{p.pattern}" for p in extra if p.search(text)]
    return reasons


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
    """Return stat + truncated patch. Merges are diffed against their first parent."""
    if len(c["parents"]) > 1:
        base = [c["parents"][0], c["sha"]]
        numstat = run_git(repo, ["diff", "--numstat", "-M"] + base, check=False)
    else:
        base = None
        numstat = run_git(repo, ["show", "--format=", "--numstat", "-M", c["sha"]], check=False)

    files, kept = [], []
    for line in numstat.splitlines():
        cols = line.split("\t")
        if len(cols) < 3:
            continue
        add, dele, path = cols[0], cols[1], cols[-1]
        if " => " in path:  # rename, keep new side
            path = re.sub(r"\{[^}]*? => ([^}]*)\}", r"\1", path)
            path = path.split(" => ")[-1]
        excluded = path_excluded(path, excludes)
        files.append({"path": path, "added": add, "deleted": dele, "excluded": excluded})
        if not excluded:
            kept.append(path)

    patch = ""
    truncated = False
    if kept and max_lines > 0:
        if base:
            raw = run_git(repo, ["diff", "-M", "-U3"] + base + ["--"] + kept, check=False)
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


def is_skipped(sha: str, skip: set[str]) -> bool:
    return any(sha.startswith(s) for s in skip)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=".", help="path to the git repository (default: .)")
    ap.add_argument("--rev", default="HEAD", help="revision to walk (default: HEAD; use --all-refs for every branch)")
    ap.add_argument("--all-refs", action="store_true", help="scan all local and remote branches")
    ap.add_argument("--since", help="only commits after this date, e.g. 2024-01-01 or '18 months ago'")
    ap.add_argument("--since-ref", help="only commits not reachable from this ref/SHA (incremental runs)")
    ap.add_argument("--max-commits", type=int, default=200, help="cap on candidates returned (newest first, default 200)")
    ap.add_argument("--skip-shas-from", help="file (e.g. existing REVIEW.md) whose cited SHAs should be skipped")
    ap.add_argument("--include-release", action="store_true",
                    help="keep release/version-bump/changelog commits (dropped by default)")
    ap.add_argument("--extra-pattern", action="append", default=[], help="extra regex matched against the message (repeatable)")
    ap.add_argument("--exclude", action="append", default=[], help="extra glob of paths to omit from diffs (repeatable)")
    ap.add_argument("--no-default-excludes", action="store_true", help="do not drop lockfiles/vendor/binaries from diffs")
    ap.add_argument("--max-diff-lines", type=int, default=250, help="max patch lines per commit (default 250)")
    ap.add_argument("--max-file-lines", type=int, default=120, help="max patch lines per file within a commit (default 120)")
    ap.add_argument("--list-only", action="store_true", help="skip diffs; just list candidates and stats")
    ap.add_argument("--format", choices=["json", "md"], default="json", help="output format (default json)")
    ap.add_argument("--output", "-o", help="write to this file instead of stdout")
    args = ap.parse_args(argv)

    repo = os.path.abspath(args.repo)
    if run_git(repo, ["rev-parse", "--is-inside-work-tree"], check=False).strip() != "true":
        if run_git(repo, ["rev-parse", "--is-bare-repository"], check=False).strip() != "true":
            raise SystemExit(f"not a git repository: {repo}")
    if run_git(repo, ["rev-parse", "--is-shallow-repository"], check=False).strip() == "true":
        print("warning: shallow clone -- history is incomplete; consider `git fetch --unshallow`", file=sys.stderr)

    rev_args = ["--all"] if args.all_refs else [args.rev]
    if args.since_ref:
        rev_args.append(f"^{args.since_ref}")
    extra_log = []
    if args.since:
        extra_log.append(f"--since={args.since}")

    extra_pats = [re.compile(p, re.I) for p in args.extra_pattern]
    excludes = ([] if args.no_default_excludes else list(DEFAULT_EXCLUDES)) + args.exclude
    skip = load_skip_shas(args.skip_shas_from) if args.skip_shas_from else set()

    all_commits = git_log(repo, rev_args + ["--"], extra_log)
    by_sha = {c["sha"]: c for c in all_commits}
    candidates: dict[str, dict] = {}

    def add(c: dict, reason: str) -> None:
        entry = candidates.setdefault(c["sha"], dict(c, reasons=[]))
        if reason not in entry["reasons"]:
            entry["reasons"].append(reason)

    for c in all_commits:
        text = c["subject"] + "\n" + c["body"]
        is_merge = len(c["parents"]) > 1
        branch = hotfix_branch_of(text) if is_merge else None
        if branch:
            add(c, f"hotfix-merge:{branch}")
            # commits that the hotfix branch brought in
            side = run_git(repo, ["rev-list", "--no-merges", f"{c['parents'][0]}..{c['sha']}"], check=False).split()
            for sha in side[:50]:
                child = by_sha.get(sha)
                if child is None:
                    found = git_log(repo, ["-1", sha], [])
                    child = found[0] if found else None
                if child:
                    add(child, f"merged-via:{c['short']}")
            continue
        if is_merge:
            continue  # ordinary merges add no new information
        if not args.include_release and RELEASE_SUBJECT.search(c["subject"]):
            continue
        for r in match_message(text, extra_pats):
            add(c, r)

    ordered = [c for c in all_commits if c["sha"] in candidates]
    # merged-in children that lie outside the walked range still need ordering
    seen = {c["sha"] for c in ordered}
    ordered += [c for s, c in candidates.items() if s not in seen]
    result = []
    skipped = 0
    for c in ordered:
        if skip and is_skipped(c["sha"], skip):
            skipped += 1
            continue
        result.append(candidates[c["sha"]])
        if len(result) >= args.max_commits:
            break

    path_counter: Counter = Counter()
    for c in result:
        if not args.list_only:
            c["diff"] = collect_diff(repo, c, excludes, args.max_diff_lines, args.max_file_lines)
            for f in c["diff"]["files"]:
                if not f["excluded"]:
                    top = "/".join(f["path"].split("/")[:2])
                    path_counter[top] += 1
        c.pop("parents", None)

    reason_counter = Counter(r.split(":")[0] for c in result for r in c["reasons"])
    head = run_git(repo, ["rev-parse", "HEAD"], check=False).strip()
    report = {
        "repo": os.path.basename(repo.rstrip("/\\")),
        "head": head,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "scanned_commits": len(all_commits),
        "candidates": len(result),
        "skipped_already_cited": skipped,
        "capped": len(candidates) - skipped > len(result),
        "reason_counts": dict(reason_counter),
        "hot_paths": path_counter.most_common(15),
        "commits": result,
    }

    text = json.dumps(report, ensure_ascii=False, indent=2) if args.format == "json" else to_markdown(report)
    if args.output:
        with open(args.output, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        print(f"wrote {report['candidates']} candidates (of {report['scanned_commits']} scanned) to {args.output}",
              file=sys.stderr)
    else:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace") if hasattr(sys.stdout, "reconfigure") else None
        print(text)
    return 0


def to_markdown(r: dict) -> str:
    lines = [
        f"# Fix-commit candidates: {r['repo']}",
        "",
        f"- HEAD: `{r['head'][:12]}`  scanned: {r['scanned_commits']}  candidates: {r['candidates']}"
        f"  skipped (already cited): {r['skipped_already_cited']}  capped: {r['capped']}",
        f"- reasons: {', '.join(f'{k}={v}' for k, v in sorted(r['reason_counts'].items()))}",
    ]
    if r["hot_paths"]:
        lines.append("- hot paths: " + ", ".join(f"`{p}` ({n})" for p, n in r["hot_paths"]))
    lines.append("")
    for c in r["commits"]:
        lines.append(f"## `{c['short']}` {c['subject']}")
        lines.append(f"_{c['date'][:10]} · {c['author']} · {', '.join(c['reasons'])}_")
        if c["body"]:
            lines += ["", "> " + c["body"].replace("\n", "\n> ")]
        d = c.get("diff")
        if d:
            changed = [f"{f['path']} (+{f['added']}/-{f['deleted']}){' [skipped]' if f['excluded'] else ''}"
                       for f in d["files"]]
            lines += ["", "Files: " + "; ".join(changed)]
            if d["patch"]:
                lines += ["", "```diff", d["patch"], "```"]
        lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())
