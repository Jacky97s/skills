<!--
generated-by: ai-code-review-instruction-generator
analyzed-head: 0d10aa85c20bafcaa67f4deab7d37d887dc5112e
analyzed-at: 2026-12-13
fix-commits-reviewed: 19 (16 behavioral, 3 dropped as noise)   guidelines: 9   categories: 6
format: Claude Code Review REVIEW.md (https://code.claude.com/docs/en/code-review-customize)
Incremental update: fetch_commits.py --since-ref <analyzed-head>, then filter_fix_commits.py --skip-shas-from REVIEW.md
-->

# Review instructions

These instructions come from this repository's own bug-fix and hotfix history. Every item under
"Always check" is a class of mistake that has already shipped here. Each item lists the fix commits
that prove it (`git show <sha>`) and says what to inspect in a diff. When you report a finding
based on an item, cite its ID (e.g. `AUTH-1`).

## What Important means here

Mark a finding Important when the change would bring back one of the failure classes under "Always
check". These have needed hotfixes here: missing ownership, tenant or role checks (`AUTH`),
lost updates or corrupted files under concurrent requests (`CONC`), code reading config keys or
defaults that don't match `config/default.yaml` (`CFG`), naive datetimes mixed with UTC-aware ones
(`TIME`), paths that only work on one OS (`PATH`), and crashes or wrong totals on None, empty or
zero input (`INPUT`). Style, naming and refactoring suggestions are Nit at most.

## Cap the nits

Report at most five Nits per review.

## Do not report

- Wording in `README.md`, `CHANGELOG.md` and other docs. Typo fixes there have never been a source of bugs.
- Lint or formatting issues and `# noqa` markers. Leave those to linters.
- Commit-message labeling (for example a feature committed as `fix:`). That is a process matter, not a code defect.
- Generated, vendored or runtime data paths (`data/`, `exports/`, `templates/` output) and lockfiles.

## Always check

| ID prefix | Category | Items |
|---|---|---|
| `AUTH` | Authorization and data scoping | 2 |
| `INPUT` | Missing, empty and boundary input | 2 |
| `CONC` | Concurrent writes to shared state | 2 |
| `CFG` | Config keys and defaults | 1 |
| `TIME` | Time zones and datetimes | 1 |
| `PATH` | Cross-platform file paths | 1 |

### AUTH — Authorization and data scoping

Two of the three hotfix branches in this repo were authorization holes: handlers that trusted the ID or the session alone.

#### AUTH-1 Scope every record lookup and listing to the caller's user and tenant
- **Why:** Handlers fetched records by ID, or listed whole tables, without checking that the data belonged to the caller. Any logged-in user could read other users' orders (IDOR), and invoices leaked across tenants. Both needed hotfix branches. Evidence: `455b916` (order fetched by ID with no ownership check, hotfix/order-idor), `f3f3b81` (invoice listing not filtered by `tenant_id`, hotfix/invoice-tenant).
- **Look for:**
  - New or changed `db.get(<table>, <id>)` calls where the ID comes from the request. The returned row's `user` or `tenant_id` must be compared against `request.user_id` or `request.tenant_id` before it is returned.
  - New `db.query("SELECT ... FROM <table>")` calls with no `WHERE tenant_id = ?` (or owner) clause, especially in `app/admin.py` and in any list or report endpoint.
  - "Not found" and "not yours" handled as one case (`order is None or order["user"] != ...`), so the response does not reveal whether a record exists.
  - Tenant or user IDs taken from request parameters instead of the authenticated `request`.

#### AUTH-2 Require an explicit role check on every privileged or destructive action
- **Why:** `delete_user` was reachable by any authenticated user because the admin role was never checked. That is a single commit, but it is a privilege-escalation and data-loss bug. Evidence: `01d8780` (admin delete with no role check).
- **Look for:**
  - New functions in `app/admin.py`, and any function that deletes, updates other users or exposes cross-user data, that don't check `request.roles` (e.g. `"admin" in request.roles`) before the side effect.
  - Role checks placed after the `db.delete` / `db.update` call, or only in the UI layer.
  - Admin helpers that take a `request` parameter but never read it.

### INPUT — Missing, empty and boundary input

Lookups that return None, empty collections, and zero values have each caused a crash or a wrong result.

#### INPUT-1 Handle None from lookups and empty collections before dereferencing or dividing
- **Why:** Code assumed a lookup always returns a record and a cart always has items. Deleted users crashed `display_name`, and an empty cart raised a division by zero in `cart_total`. Evidence: `b809fc7` (None user subscripted), `5f20629` (division by `len(items)` on empty cart), `455b916` (also had to handle `order is None`).
- **Look for:**
  - Results of `get_user`, `db.get` and similar lookups being subscripted (`x["field"]`) with no `is None` branch.
  - Division by `len(...)`, by a count or by a quantity with no zero/empty guard. Averages and per-item math in `app/orders.py` and reports.
  - Direct `cart["items"]` / `dict[key]` access on optional fields where `.get(key) or []` is needed.

#### INPUT-2 Validate numeric inputs with explicit comparisons, not truthiness
- **Why:** `if not quantity` rejected a valid 0 (free samples) and let negative quantities through, which produce negative order totals. This is a money-affecting validation bug. Evidence: `fc5b84f` (truthiness check on quantity).
- **Look for:**
  - `if not <number>` / `if <number>` used to validate quantities, prices, limits or IDs. Expect `is None` plus an explicit range check (`< 0`, `> max`).
  - New numeric parameters in `create_order` or cart code with no lower or upper bound, for example quantities not checked against the configured `max_items`.

### CONC — Concurrent writes to shared state

The service runs several workers. Code that is correct with a single process has oversold stock and corrupted files.

#### CONC-1 Make check-then-update on shared rows a single atomic statement
- **Why:** `reserve` read stock, checked it in Python and then wrote the decremented count. Two concurrent checkouts both passed the check and oversold the SKU. This is a single commit, but it caused data integrity and financial loss. Evidence: `ae5c0ad` (read-modify-write on stock count).
- **Look for:**
  - A `db.get` followed by a `db.update` of a value computed from what was read (counts, balances, stock, status transitions). Expect a conditional `UPDATE ... SET x = x - ? WHERE ... AND x >= ?`, with the affected row count checked, or an explicit transaction or lock.
  - Code that ignores the row count returned by `db.execute` for a conditional update.

#### CONC-2 Write files atomically (temp file plus `os.replace`), never truncate in place
- **Why:** `save_json` opened the target with `"w"`. When two workers saved at once, the settings file was left truncated or interleaved, and this needed a hotfix. Evidence: `ae0e0f3` (in-place write corrupted settings, hotfix).
- **Look for:**
  - `open(path, "w")` on any file that other workers or later requests read (settings, JSON state, exports). Expect writing to a temp file in the same directory, then `os.replace`.
  - Temp file names that are fixed (`path + ".tmp"`) where two writers can still collide. Suggest a unique suffix if the change adds more concurrent writers.
  - Append or read-modify-write on shared files without locking.

### CFG — Config keys and defaults

`app/config.py` has been fixed twice for the same mistake. Each time, the feature commit that added the key introduced it.

#### CFG-1 Keep config keys and fallback defaults in `app/config.py` identical to `config/default.yaml`
- **Why:** Code read a key name that differs from the one in `config/default.yaml` and used a fallback default that differs from the file's value. The configured setting was silently ignored and the hard-coded default won. This happened for the request timeout and again for the cart limit. Evidence: `3fbc674` (`timeout` vs `request_timeout`, default 10 vs 30), `9813d6e` (`max_cart_items` vs `max_items`, default 100 vs 50).
- **Look for:**
  - Any new or renamed `cfg.get("<key>", <default>)` or `cfg["<key>"]` in `app/config.py`. Check that the exact key exists in `config/default.yaml` and that the fallback equals the YAML value.
  - Feature PRs that touch only one of `app/config.py` and `config/default.yaml`, or that add a key to both under different names.
  - Internal names (the returned dict key) that differ from the YAML key. Flag these when they make a mismatch easy to miss.

### TIME — Time zones and datetimes

Timestamps have been stored and compared in local time twice.

#### TIME-1 Use timezone-aware UTC datetimes everywhere. Never mix naive and aware values
- **Why:** Naive `datetime.now()` stored order timestamps in server-local time. A naive "now" compared against UTC-aware token expiries gave wrong results (or `TypeError`) depending on the host. Evidence: `603af90` (orders stored local naive time), `00e4cb4` (naive now vs aware `expires_at`).
- **Look for:**
  - `datetime.datetime.now()` or `utcnow()` without `tz=datetime.timezone.utc`, and `datetime.datetime(y, m, d)` built without `tzinfo`.
  - Comparisons or subtraction between a value from the DB or a token and a freshly built datetime. Both sides must be aware UTC.
  - Day-boundary or window helpers (e.g. `daily_window` in `app/reports.py`, which still builds naive datetimes). Flag changes that use them together with aware timestamps.

### PATH — Cross-platform file paths

Paths built for one OS have broken on another twice in `app/storage.py`.

#### PATH-1 Build paths with `os.path.join`/`pathlib` and match on-disk filename case exactly
- **Why:** Paths concatenated with `"/"` broke exports on Windows. A hard-coded separator plus an uppercase `.TXT` extension worked on case-insensitive filesystems but failed on Linux. Evidence: `fa9a17d` (`"/"` concatenation broke Windows), `98d28a8` (separator and `.TXT` vs `.txt` on Linux).
- **Look for:**
  - String concatenation or f-strings containing `/` or `\\` to build filesystem paths, especially from `cfg["export_dir"]` or template names.
  - File extensions or names whose case differs from the files in the repo (e.g. `.TXT` vs `.txt`).
  - Relative paths like `"templates"` that depend on the current working directory. Note these if the change adds new ones.

<!-- Human-maintained sections below are preserved across regenerations. -->
