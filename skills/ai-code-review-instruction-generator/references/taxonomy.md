# Root-cause taxonomy

A vocabulary for labeling fix commits. Use the family names as starting points; split or rename
categories to match what the repository actually shows. Each entry lists diff signals that suggest
the family and the kind of guideline it usually produces.

## Contents
1. Null, empty and boundary handling
2. Input validation and invalid values
3. Time, date and timezone
4. Locale, encoding and text
5. Authorization and permission checks
6. Configuration / code drift
7. Cross-platform paths and environment
8. Concurrency, races and ordering
9. Resource lifecycle and cleanup
10. Error handling and failure paths
11. API / contract compatibility
12. State mutation and aliasing
13. Data persistence and migrations
14. Numeric precision and units
15. Caching and invalidation
16. Security-sensitive handling
17. Performance regressions
18. Build, packaging and type declarations

---

### 1. Null, empty and boundary handling
- **Signals:** added `if (!x)`, `?.`, `?? default`, `len == 0`, `<=` changed to `<`, off-by-one index changes, first/last element special cases.
- **Typical guideline:** Every function that receives collections, optional values or ranges must define behavior for empty, missing, single-element and max-boundary inputs.

### 2. Input validation and invalid values
- **Signals:** new guards for NaN/Invalid Date/undefined, early returns, `isValid()` checks before calling platform APIs, try/catch around parsing.
- **Typical guideline:** Validate at public entry points; never pass unchecked user input into APIs that throw (`Intl`, `JSON.parse`, regex constructors, DB drivers).

### 3. Time, date and timezone
- **Signals:** `getTimezoneOffset`, `UTC`, DST, `Intl.DateTimeFormat`, `Date.now()` mocked in tests, month index ±1, week-start changes.
- **Typical guideline:** Never derive one zone's offset from the host's local zone; be explicit about UTC vs local; test across DST transitions and non-UTC hosts.

### 4. Locale, encoding and text
- **Signals:** locale files, plural rules, meridiem, Unicode/regex flags, byte vs char length, BOM handling, `toLowerCase()` locale issues.
- **Typical guideline:** Locale data must implement the full contract (plurals, ordinals, meridiem); text handling must not assume ASCII or one byte per char.

### 5. Authorization and permission checks
- **Signals:** added role/ownership checks, middleware added to a route, `403` paths, tenant/org id filters added to queries.
- **Typical guideline:** Every new endpoint/handler/query must enforce the same authorization as its siblings; object-level access must be checked, not just authentication.

### 6. Configuration / code drift
- **Signals:** default values changed in two places, env var renamed, schema vs code mismatch, feature flags, docs/config/sample files changed alongside code.
- **Typical guideline:** A setting must have a single source of truth; changing a key, default or schema requires updating every consumer, sample config and doc in the same change.

### 7. Cross-platform paths and environment
- **Signals:** `path.join`/`os.path` replacing string concat, `\\` vs `/`, case sensitivity, line endings, shell differences, `process.platform` branches.
- **Typical guideline:** Build paths with path APIs, never concatenate separators; don't assume POSIX shell, case-sensitive FS or `\n` line endings.

### 8. Concurrency, races and ordering
- **Signals:** locks/mutexes, `await` added, debounce, idempotency keys, `SELECT ... FOR UPDATE`, retries, event ordering, double-submit guards.
- **Typical guideline:** Shared state touched by concurrent callers needs explicit synchronization; async flows must not assume completion order.

### 9. Resource lifecycle and cleanup
- **Signals:** `finally`, `close()`, `defer`, `removeEventListener`, unsubscribe, timers cleared, context managers.
- **Typical guideline:** Every acquired resource (handle, listener, timer, connection) needs a release on all paths including errors.

### 10. Error handling and failure paths
- **Signals:** swallowed exceptions replaced, error propagated, fallback added, `catch` narrowed, error message improved.
- **Typical guideline:** Failures must be surfaced or handled deliberately; no empty catch blocks; fallbacks must not mask data corruption.

### 11. API / contract compatibility
- **Signals:** reverts of breaking changes, overloads restored, deprecated param re-added, plugin hooks, semver-related fixes, public type changes.
- **Typical guideline:** Changes to public APIs, plugin hooks, CLI flags or wire formats must stay backward compatible or be explicitly versioned.

### 12. State mutation and aliasing
- **Signals:** `clone()`/spread/copy added, immutable returns, shared default objects, mutation of arguments, deep vs shallow merge.
- **Typical guideline:** Don't mutate inputs or shared defaults; methods documented as immutable must return new instances; merges of nested config must be deep where intended.

### 13. Data persistence and migrations
- **Signals:** migration fixes, nullable columns, default values, index added, serialization format changes, backfill scripts.
- **Typical guideline:** Schema changes must be backward compatible with running code and existing rows; migrations must be reversible or safe to re-run.

### 14. Numeric precision and units
- **Signals:** float rounding, integer overflow, `Math.round`/`floor` changes, ms vs s, currency in floats, percentage scaling.
- **Typical guideline:** Be explicit about units and rounding mode; never use floats for money; watch truncation in integer division.

### 15. Caching and invalidation
- **Signals:** cache keys extended, TTL changes, memoization removed, stale-while-revalidate fixes.
- **Typical guideline:** Cache keys must include every input that affects the result; writes must invalidate dependent entries.

### 16. Security-sensitive handling
- **Signals:** escaping/sanitization added, SQL parameterization, path traversal checks, secret removed from logs, CSRF/CORS changes.
- **Typical guideline:** Treat all external input as hostile at sinks (HTML, SQL, shell, filesystem, logs).

### 17. Performance regressions
- **Signals:** regex/object hoisted out of hot paths, N+1 queries fixed, pagination added, quadratic loops removed.
- **Typical guideline:** Don't allocate/compile in hot paths or per-call; bound work proportional to input size.

### 18. Build, packaging and type declarations
- **Signals:** `.d.ts` fixes, `package.json` exports/main, missing files in package, ESM/CJS interop, bundler config.
- **Typical guideline:** Public type declarations and package entry points must match the runtime; new modules must be exported and typed in the same change.
