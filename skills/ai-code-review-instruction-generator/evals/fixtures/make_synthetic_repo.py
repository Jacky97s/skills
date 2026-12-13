#!/usr/bin/env python3
"""Build a small synthetic git repo with planted bug-fix classes and noise, for skill evals.

The repo ("tinyshop", a toy Python order service) contains:
  * six planted root-cause classes, each fixed 2-3 times in different files/shapes:
      NULL (missing/empty/zero input), TIME (naive vs UTC datetimes), AUTHZ (missing ownership/role/
      tenant checks), CONFIG (config file vs code drift), PATH (cross-platform paths),
      RACE (check-then-act / non-atomic writes)
  * noise commits that a good analysis must NOT cite as evidence: typo/doc/lint "fixes",
    a feature labeled `fix:`, a release commit whose body says "Bug Fixes"
  * one hotfix/* branch merged GitLab-style and one GitHub-style
Commit dates/authors are fixed, so SHAs are deterministic for a given git version.

Usage:
  python make_synthetic_repo.py <dest-dir> [--with-review]   # --with-review adds a hand-written REVIEW.md
Writes <dest-dir>/../<name>-truth.json mapping short SHA -> class ("noise" for noise).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

DATE = 1735689600  # 2025-01-01T00:00:00Z
STEP = 86400


class Repo:
    def __init__(self, path: str):
        self.path, self.n, self.truth = path, 0, {}
        os.makedirs(path, exist_ok=False)
        self.git("init", "-q", "-b", "main")

    def git(self, *args: str) -> str:
        env = dict(os.environ, GIT_AUTHOR_NAME="Dev", GIT_AUTHOR_EMAIL="dev@example.com",
                   GIT_COMMITTER_NAME="Dev", GIT_COMMITTER_EMAIL="dev@example.com",
                   GIT_AUTHOR_DATE=f"{DATE + self.n * STEP} +0000",
                   GIT_COMMITTER_DATE=f"{DATE + self.n * STEP} +0000")
        return subprocess.run(["git", "-C", self.path, "-c", "commit.gpgsign=false"] + list(args),
                              check=True, capture_output=True, text=True, env=env).stdout.strip()

    def write(self, rel: str, text: str) -> None:
        full = os.path.join(self.path, rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text.lstrip("\n"))

    def replace(self, rel: str, old: str, new: str) -> None:
        full = os.path.join(self.path, rel)
        with open(full, encoding="utf-8") as fh:
            s = fh.read()
        assert old in s, (rel, old)
        with open(full, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(s.replace(old, new, 1))

    def commit(self, msg: str, label: str | None = None) -> str:
        self.n += 1
        self.git("add", "-A")
        self.git("commit", "-q", "-m", msg)
        sha = self.git("rev-parse", "--short=7", "HEAD")
        if label:
            self.truth[sha] = label
        return sha

    def merge(self, branch: str, msg: str, label: str | None = None) -> str:
        self.n += 1
        self.git("merge", "-q", "--no-ff", branch, "-m", msg)
        sha = self.git("rev-parse", "--short=7", "HEAD")
        if label:
            self.truth[sha] = label
        return sha


def build(dest: str, with_review: bool) -> dict:
    r = Repo(dest)
    r.write("README.md", "# tinyshop\n\nA tiny order service. Run with `python -m app`.\n")
    r.write("config/default.yaml", "db_path: data/shop.db\nrequest_timeout: 30\nexport_dir: exports\n")
    r.write("app/__init__.py", "")
    r.write("app/config.py", '''
import yaml

def load(path="config/default.yaml"):
    with open(path) as fh:
        cfg = yaml.safe_load(fh)
    return {
        "db_path": cfg["db_path"],
        "timeout": cfg.get("timeout", 10),
        "export_dir": cfg["export_dir"],
    }
''')
    r.write("app/users.py", '''
USERS = {}

def get_user(user_id):
    return USERS.get(user_id)

def display_name(user_id):
    user = get_user(user_id)
    return user["first"] + " " + user["last"]
''')
    r.write("app/orders.py", '''
import datetime
from app import db

def create_order(user, items, quantity):
    if not quantity:
        raise ValueError("quantity required")
    total = sum(i["price"] for i in items) * quantity
    return db.insert("orders", {"user": user["id"], "total": total,
                                "created": datetime.datetime.now()})

def get_order(request, order_id):
    return db.get("orders", order_id)

def cart_total(cart):
    return sum(i["price"] for i in cart["items"]) / len(cart["items"])
''')
    r.write("app/admin.py", '''
from app import db

def delete_user(request, user_id):
    db.delete("users", user_id)

def list_invoices(request):
    return db.query("SELECT * FROM invoices")
''')
    r.write("app/reports.py", '''
import datetime

def daily_window(day):
    start = datetime.datetime(day.year, day.month, day.day)
    return start, start + datetime.timedelta(days=1)

def is_expired(token):
    return token["expires_at"] < datetime.datetime.now()
''')
    r.write("app/storage.py", '''
import os

def export_path(cfg, name):
    return cfg["export_dir"] + "/" + name + ".csv"

def load_template(name):
    return open("templates/" + name + ".TXT").read()

def save_json(path, text):
    with open(path, "w") as fh:
        fh.write(text)
''')
    r.write("app/inventory.py", '''
from app import db

def reserve(sku, n):
    stock = db.get("stock", sku)
    if stock["count"] >= n:
        db.update("stock", sku, {"count": stock["count"] - n})
        return True
    return False
''')
    r.commit("Initial tinyshop service")

    # ---- planted fixes interleaved with features and noise ----
    r.replace("app/users.py", 'user = get_user(user_id)\n    return', 'user = get_user(user_id)\n    if user is None:\n        return "unknown"\n    return')
    r.commit("fix: display_name crashes for deleted users", "NULL")

    r.write("app/search.py", "def search(q):\n    return [x for x in q.split() if x]\n")
    r.commit("feat: add naive search")

    r.replace("app/orders.py", "datetime.datetime.now()})", "datetime.datetime.now(datetime.timezone.utc)})")
    r.commit("fix(orders): store order timestamps in UTC", "TIME")

    r.replace("README.md", "Run with", "Start with")
    r.commit("fix: typo in README", "noise")

    # hotfix branch, GitLab-style merge: missing ownership check
    r.git("checkout", "-q", "-b", "hotfix/order-idor")
    r.replace("app/orders.py", 'def get_order(request, order_id):\n    return db.get("orders", order_id)',
              'def get_order(request, order_id):\n    order = db.get("orders", order_id)\n'
              '    if order is None or order["user"] != request.user_id:\n        raise PermissionError("not your order")\n    return order')
    r.commit("Check order ownership before returning it", "AUTHZ")
    r.git("checkout", "-q", "main")
    r.merge("hotfix/order-idor", "Merge branch 'hotfix/order-idor' into 'main'", "AUTHZ")

    r.replace("app/config.py", '"timeout": cfg.get("timeout", 10)', '"timeout": cfg.get("request_timeout", 30)')
    r.commit("fix: request timeout ignored config file (key mismatch and different default)", "CONFIG")

    r.replace("app/storage.py", 'return cfg["export_dir"] + "/" + name + ".csv"', 'return os.path.join(cfg["export_dir"], name + ".csv")')
    r.commit("fix: export path broken on Windows", "PATH")

    r.replace("app/orders.py", 'return sum(i["price"] for i in cart["items"]) / len(cart["items"])',
              'items = cart.get("items") or []\n    if not items:\n        return 0\n    return sum(i["price"] for i in items) / len(items)')
    r.commit("fix: cart_total divides by zero on empty cart", "NULL")

    r.write("app/export.py", "import csv\n\ndef export_csv(rows, fh):\n    csv.writer(fh).writerows(rows)\n")
    r.commit("fix: add CSV export", "noise")

    r.replace("app/inventory.py", 'stock = db.get("stock", sku)\n    if stock["count"] >= n:\n        db.update("stock", sku, {"count": stock["count"] - n})\n        return True\n    return False',
              'return db.execute("UPDATE stock SET count = count - ? WHERE sku = ? AND count >= ?", (n, sku, n)) == 1')
    r.commit("fix: overselling when two checkouts reserve the same sku concurrently", "RACE")

    r.replace("app/admin.py", 'def delete_user(request, user_id):\n', 'def delete_user(request, user_id):\n    if "admin" not in request.roles:\n        raise PermissionError("admin only")\n')
    r.commit("fix(admin): delete_user callable by any logged-in user", "AUTHZ")

    r.replace("app/search.py", "return [x for x in q.split() if x]", "return [x for x in q.split() if x]  # noqa")
    r.commit("fix: lint warnings", "noise")

    r.replace("app/reports.py", "return token[\"expires_at\"] < datetime.datetime.now()", "return token[\"expires_at\"] < datetime.datetime.now(datetime.timezone.utc)")
    r.commit("fix: token expiry compared naive local time with aware UTC timestamps", "TIME")

    r.replace("app/storage.py", 'open("templates/" + name + ".TXT")', 'open(os.path.join("templates", name + ".txt"))')
    r.commit("fix: templates not found on Linux (case-sensitive extension, hard-coded separator)", "PATH")

    r.replace("config/default.yaml", "export_dir: exports\n", "export_dir: exports\nmax_items: 50\n")
    r.replace("app/config.py", '"export_dir": cfg["export_dir"],', '"export_dir": cfg["export_dir"],\n        "max_items": cfg.get("max_cart_items", 100),')
    r.commit("feat: configurable cart size limit")
    r.replace("app/config.py", 'cfg.get("max_cart_items", 100)', 'cfg.get("max_items", 50)')
    r.commit("fix: cart limit from config never applied", "CONFIG")

    r.write("CHANGELOG.md", "## 1.1.0\n\n### Bug Fixes\n\n* display_name crash\n* UTC timestamps\n")
    r.commit("chore(release): 1.1.0\n\n### Bug Fixes\n\n* display_name crash\n* UTC timestamps", "noise")

    # hotfix branch, GitHub-style merge: tenant scoping
    r.git("checkout", "-q", "-b", "hotfix/invoice-tenant")
    r.replace("app/admin.py", 'return db.query("SELECT * FROM invoices")', 'return db.query("SELECT * FROM invoices WHERE tenant_id = ?", (request.tenant_id,))')
    r.commit("Scope invoice listing to the caller's tenant", "AUTHZ")
    r.git("checkout", "-q", "main")
    r.merge("hotfix/invoice-tenant", "Merge pull request #42 from dev/hotfix/invoice-tenant", "AUTHZ")

    r.replace("app/orders.py", "    if not quantity:\n", "    if quantity is None or quantity < 0:\n")
    r.commit("fix: orders with quantity 0 rejected (free samples) while negative allowed", "NULL")

    r.replace("app/storage.py", 'def save_json(path, text):\n    with open(path, "w") as fh:\n        fh.write(text)',
              'def save_json(path, text):\n    tmp = path + ".tmp"\n    with open(tmp, "w") as fh:\n        fh.write(text)\n    os.replace(tmp, path)')
    r.commit("hotfix: corrupted settings file when two workers save at once", "RACE")

    r.replace("README.md", "# tinyshop", "# tinyshop\n\nSee docs.")
    r.commit("docs: fix broken link", "noise")

    if with_review:
        r.write("REVIEW.md", '''
# Review instructions

Hand-written by the team, Q3.

## Do not report

- Formatting; black and ruff run in CI.
- Anything under `migrations/` generated by the ORM.

## Always check

- Never log request bodies or tokens.
- Every new admin endpoint is listed in `docs/admin.md`.
''')
        r.commit("docs: add team REVIEW.md")
        # one more fix after the hand-written file
        r.replace("app/reports.py", "start = datetime.datetime(day.year, day.month, day.day)",
                  "start = datetime.datetime(day.year, day.month, day.day, tzinfo=datetime.timezone.utc)")
        r.commit("fix: daily report window used server local midnight", "TIME")

    return r.truth


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    dest = os.path.abspath(sys.argv[1])
    truth = build(dest, "--with-review" in sys.argv)
    out = dest.rstrip("/\\") + "-truth.json"
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(truth, fh, indent=2)
    print(f"built {dest} ({len(truth)} labeled commits) -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
