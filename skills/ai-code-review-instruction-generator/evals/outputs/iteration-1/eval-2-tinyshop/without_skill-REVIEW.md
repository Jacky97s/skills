# Review guidelines

tinyshop is a small multi-tenant order service (Python, `app/`, config in
`config/default.yaml`). Every rule below comes from a bug we already had to fix
after it reached `main`, most of them as hotfixes. Treat these as the main
things to check on every PR. Commit hashes are listed so you can look at the
original fix.

## Always flag (Important)

### 1. Missing authorization, ownership, or tenant scoping
Hotfixes: `455b916` (order IDOR), `01d8780` (any user could call `delete_user`),
`f3f3b81` (invoices listed across tenants).

- Any function that takes a `request` and reads, changes, or deletes data must
  check who the caller is. For per-user records, compare the owner to
  `request.user_id`. Admin actions must check `"admin" in request.roles`.
  Tenant data must filter by `request.tenant_id`.
- Flag any query on a tenant-owned table (`invoices`, `orders`, `users`, and
  so on) that has no `tenant_id` / owner filter, and any `SELECT *` with no
  `WHERE` in a handler.
- Flag `db.get(table, id)` results that go back to the caller without an
  ownership check. Return the same error for "missing" and "not yours" so the
  response can't be used to find out which IDs exist.
- New endpoints in `admin.py` need a role check before they touch the DB.

### 2. Naive vs. timezone-aware datetimes
Fixes: `603af90`, `00e4cb4`.

- Flag `datetime.datetime.now()` or `utcnow()` with no `tz`, and
  `datetime.datetime(y, m, d)` built with no `tzinfo`. Stored timestamps and
  comparisons must use `datetime.now(datetime.timezone.utc)`.
- Flag comparisons or subtraction between a stored/token timestamp and a
  locally built datetime unless both are clearly aware UTC.
- `reports.daily_window` still builds naive datetimes. Flag new code that calls
  it or copies it for comparisons against stored UTC values.

### 3. Config keys or defaults that don't match `config/default.yaml`
Fixes: `3fbc674` (`timeout` vs `request_timeout`, default 10 vs 30),
`9813d6e` (`max_cart_items` vs `max_items`, default 100 vs 50).

- When a PR adds or changes `cfg.get("<key>", <default>)` in `app/config.py`,
  check that `<key>` is spelled exactly as it is in `config/default.yaml` and
  that the code default equals the YAML value. A wrong key fails silently,
  because `.get` quietly falls back to the default.
- If a PR adds a key to only one of the two files (code or YAML), flag it.

### 4. Non-portable file paths
Fixes: `fa9a17d` (Windows export path), `98d28a8` (Linux template lookup).

- Flag paths built by joining strings with `"/"` or `"\\"`. Use
  `os.path.join` or `pathlib`.
- Flag file names or extensions whose case doesn't match the files on disk
  (for example `.TXT` vs `.txt`). Linux filesystems are case-sensitive.
- Flag relative paths that only work from one working directory, unless the
  repo already depends on that.

### 5. Races: check-then-act and non-atomic writes
Hotfix `ae0e0f3` (settings file corrupted by two workers), fix `ae5c0ad`
(inventory oversold under concurrent checkout).

- Flag code that reads a value, checks it in Python, and then writes it back
  (stock, balances, counters, quotas). Ask for one atomic conditional
  statement (`UPDATE ... SET x = x - ? WHERE ... AND x >= ?`) with the
  affected row count checked, or a transaction or lock.
- Flag writes straight to a shared file with `open(path, "w")`. Write to a
  temp file in the same directory, then `os.replace`. The temp name has to be
  unique per writer (`tempfile.NamedTemporaryFile(dir=..., delete=False)`).
  A fixed `path + ".tmp"`, which `storage.save_json` still uses, races when
  two writers run at once.

### 6. Missing None, empty, or boundary handling
Fixes: `b809fc7` (deleted user returns `None`), `5f20629` (divide by zero on
empty cart), `fc5b84f` (`if not quantity` rejected 0 and let negatives
through).

- Lookups that can miss (`dict.get`, `USERS.get`, `db.get`) must be checked
  for `None` before indexing.
- Division by `len(...)` or by a count needs a guard for zero.
- For numbers, flag truthiness checks (`if not x`, `if x`) used as
  validation, because 0 is a valid value but is falsy. Ask for explicit
  checks: `is None`, a type check, and range bounds (negatives, upper limits
  such as `max_items`).
- Quantities, prices, and totals should be checked for negative or
  non-integer values before money is computed.

## Also flag

- A bug fix with no test that reproduces the bug. The repo has no tests yet,
  and none of the fixes above added one. Every fix in the classes above should
  come with a regression test.
- Lint warnings silenced with a blanket `# noqa` (see `c09176c`) instead of
  being fixed or given a specific code with a reason.
- Commit/PR titles that don't match the change, such as `fix:` on a new
  feature (`54362fe` "fix: add CSV export"). This makes our fix history and
  changelog wrong.
- `CHANGELOG.md` not updated for user-visible fixes. 1.1.0 lists 2 of roughly
  9 fixes.

## Usually skip

- Formatting and import order, which linters handle.
- Docs-only and README wording changes, unless a link or command is wrong.
- Style preferences that don't change behavior.

## How to report

- Lead with findings from the six classes above. Name the class (for example
  "Tenant scoping") and the line.
- When a PR fixes one instance of a class, check the rest of the diff and the
  same module for sibling instances. Our history is full of one-at-a-time
  fixes of the same mistake (two timezone fixes, two path fixes, two config-key
  fixes).
