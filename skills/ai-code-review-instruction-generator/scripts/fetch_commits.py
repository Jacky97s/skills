#!/usr/bin/env python3
"""Step 1 of ai-code-review-instruction-generator: fetch commits from a git repository.

Dumps commit metadata (sha, parents, author, date, subject, body) for a revision range to JSON.
It only reads, using plain `git` with no GitHub/GitLab API, so it works on any host and any OS.
Python 3.8+, standard library only.

Examples:
  python fetch_commits.py --repo . -o commits.json
  python fetch_commits.py --repo ../app --since "18 months ago" -o commits.json
  python fetch_commits.py --repo . --since-ref 1a2b3c4 -o commits.json     # incremental
  python fetch_commits.py --repo . --all-refs -o commits.json              # every branch

Next step: filter_fix_commits.py --commits commits.json --repo <same repo>
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone

FIELD = "\x1f"
RECORD = "\x1e"
LOG_FORMAT = FIELD.join(["%H", "%h", "%P", "%an", "%aI", "%s", "%b"]) + RECORD


def run_git(repo: str, args: list[str], check: bool = True) -> str:
    """Run git without a shell, decoding output as UTF-8 regardless of platform locale."""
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
            "sha": sha.strip(), "short": short.strip(), "parents": parents.split(),
            "author": author, "date": date, "subject": subject, "body": body.strip(),
        })
    return commits


def git_log(repo: str, rev_args: list[str], extra: list[str] | None = None) -> list[dict]:
    return parse_log(run_git(repo, ["log", f"--format={LOG_FORMAT}"] + (extra or []) + rev_args))


def check_repo(repo: str) -> None:
    inside = run_git(repo, ["rev-parse", "--is-inside-work-tree"], check=False).strip() == "true"
    bare = run_git(repo, ["rev-parse", "--is-bare-repository"], check=False).strip() == "true"
    if not (inside or bare):
        raise SystemExit(f"not a git repository: {repo}")
    if run_git(repo, ["rev-parse", "--is-shallow-repository"], check=False).strip() == "true":
        print("warning: shallow clone; history is incomplete. Consider `git fetch --unshallow`", file=sys.stderr)


def write_json(obj: dict, output: str | None) -> None:
    text = json.dumps(obj, ensure_ascii=False, indent=2)
    if output:
        with open(output, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
    else:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        print(text)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=".", help="path to the git repository (default: .)")
    ap.add_argument("--rev", default="HEAD", help="revision to walk (default: HEAD)")
    ap.add_argument("--all-refs", action="store_true", help="walk all local and remote branches instead of --rev")
    ap.add_argument("--since", help="only commits after this date, e.g. 2024-01-01 or '18 months ago'")
    ap.add_argument("--since-ref", help="only commits not reachable from this ref/SHA (incremental runs)")
    ap.add_argument("--output", "-o", help="write JSON here instead of stdout")
    args = ap.parse_args(argv)

    repo = os.path.abspath(args.repo)
    check_repo(repo)
    rev_args = ["--all"] if args.all_refs else [args.rev]
    if args.since_ref:
        rev_args.append(f"^{args.since_ref}")
    extra = [f"--since={args.since}"] if args.since else []
    commits = git_log(repo, rev_args + ["--"], extra)

    write_json({
        "repo": os.path.basename(repo.rstrip("/\\")),
        "repo_path": repo,
        "head": run_git(repo, ["rev-parse", "HEAD"], check=False).strip(),
        "range": " ".join(rev_args),
        "since": args.since,
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "count": len(commits),
        "commits": commits,
    }, args.output)
    if args.output:
        print(f"fetched {len(commits)} commits to {args.output}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
