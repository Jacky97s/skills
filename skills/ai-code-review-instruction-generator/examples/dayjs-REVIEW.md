<!--
generated-by: ai-code-review-instruction-generator
source-repo: https://github.com/iamkun/dayjs (example run; read-only clone)
analyzed-head: 86949ca09f12ad94762ce676ba9611b44369be44
analyzed-at: 2026-12-13
fix-commits-reviewed: 405 candidates (1661 commits scanned); ~80 diffs read in depth, the rest triaged by subject + touched files
guidelines: 20   categories: 8
format: Claude Code Review REVIEW.md (https://code.claude.com/docs/en/code-review-customize)
Incremental update: fetch_commits.py --since-ref 86949ca09f12, then filter_fix_commits.py --skip-shas-from REVIEW.md
-->

# Review instructions

These instructions are distilled from this repository's own bug-fix history. Every item under
"Always check" is a class of mistake that has shipped here before. Each one names the fix commits
that prove it (`git show <sha>`) and says what to inspect in a diff. When you report a finding
based on an item, cite its ID (e.g. `TZ-2`).

## What Important means here

Reserve Important for changes that would reintroduce one of the failure classes below: wrong
dates/times on non-UTC hosts or across DST, wrong calendar arithmetic, crashes or `RangeError` on
invalid/null input, one plugin breaking another, parse/format output changes, broken locale
behavior, type declarations or package entry points that break consumers, or reverting the
behavior of an earlier fix. Style, naming and refactoring suggestions are Nit at most.

## Cap the nits

Report at most five Nits per review.

## Do not report

- Wording or translation choices inside a single locale file. Do report missing locale keys or wrong value shapes (see `LOC-1`).
- Generated or build output (`esm/`, `dist/`, `*.min.js`), lockfiles and `CHANGELOG.md`.
- Formatting and lint issues CI already enforces.
- Test-only code that intentionally constructs invalid dates or mutable instances.

## Always check

| ID prefix | Category | Items |
|---|---|---|
| `TZ` | Time zones, UTC mode and DST | 3 |
| `CAL` | Calendar arithmetic and boundaries | 3 |
| `IN` | Invalid, null and empty input | 2 |
| `PLG` | Plugin composition and shared state | 3 |
| `FMT` | Parsing, format tokens and precision | 3 |
| `LOC` | Locale data contract | 2 |
| `API` | Public types, packaging and hot paths | 3 |
| `REG` | Fix-of-a-fix regressions | 1 |

### TZ — Time zones, UTC mode and DST

The largest single source of fixes. Most bugs only reproduce on a host that is not in UTC or on a date near a DST switch, so CI running in UTC hides them.

#### TZ-1 Derive offsets from the instant being processed, never from the host's current local zone
- **Why:** Offsets taken from `new Date()`, `d()` or a value cached when the plugin loaded are correct only for "now" in the machine's zone; they break across DST transitions and on servers in other zones. Evidence: `e27ee80` (`.tz()` offset used host DST), `27d1c50` (`valueOf` used `new Date().getTimezoneOffset()`), `71bed15` (offset cached at plugin install), `3d73543` (utc plugin DST), `f8da3fe` (diff across DST), `86cd839` (adding days across DST).
- **Look for:**
  - `getTimezoneOffset()` / `utcOffset()` called on a fresh `new Date()` or `d()` instead of the instance's own `$d`.
  - Module- or install-time constants that capture an offset or "now".
  - Day/week arithmetic done in raw milliseconds instead of calendar setters (a day is not always 24h).
  - New timezone logic without tests run under a non-UTC `TZ` and on DST boundary dates.

#### TZ-2 Carry UTC/offset mode through every code path that builds a new instance
- **Why:** Helpers that internally call `d()`, `dayjs()` or `new Date()` silently drop the caller's UTC mode, fixed offset or timezone and compute in local time. Evidence: `f2e5f32` (isoWeek in UTC mode), `fe90bb6` (objectSupport in UTC), `a385d5c` (`fromNow` in UTC), `4141084` (`startOf`/`endOf` in UTC), `28ae070` (UTC add month shifted hour), `747c0fb` (comparing UTC vs local instance).
- **Look for:**
  - Factory calls inside methods/plugins that do not pass `this.$u`, `$offset` or `$x` (e.g. `d()` where `d.utc()` or `{ utc: this.$u }` is needed).
  - Comparisons/diffs between instances whose modes may differ.
  - Each new feature exercised in local, `utc()` and `tz()` modes.

#### TZ-3 Treat offset `0` as a real value and keep a single definition of "offset 0 means UTC mode"
- **Why:** Truthiness checks on offsets and inconsistent rules for zero offset caused repeated bugs — the same `utc:` line in the timezone conversion was flipped in opposite directions by two fixes. Evidence: `d0e6738` / `b575c81` (zero-offset rule changed then changed back), `fefdcd4` (`.utcOffset(0, true)` and its clone differed), `b254964` (`format` printed offset when it was 0).
- **Look for:**
  - `if (offset)`, `!Number(offset)`, `offset || …` where `0` is a valid offset.
  - Special-case branches for zero offset; confirm the clone/serialize/format paths agree with them.


### CAL — Calendar arithmetic and boundaries

#### CAL-1 Treat months and years as calendar units, not fixed durations
- **Why:** Converting months to a fixed number of milliseconds or days produces wrong results across month lengths and leap years. Evidence: `3b1060f` (Duration add/subtract ignored days in month), `f0a0b54` (`MILLISECONDS_A_MONTH` = 30 days), `d058f4a` (setting month on the 31st overflowed), `800f6c9` (fractional day/week add).
- **Look for:**
  - Constants like `DAYS * 30` or `ms / MONTH`; any month/year math done via `asMilliseconds()`.
  - Month/year setters on dates 29–31 and Feb 29; clamp to `daysInMonth()`.

#### CAL-2 Week and week-year calculations must honor locale `weekStart`/`yearStart` and year-end edges
- **Why:** Week numbering near Dec 31 / Jan 1 and for locales whose week does not start on Sunday has been fixed many times. Evidence: `fa03689` (`week()` near year end), `344bdc0` (weekYear in January), `79b86db` (wrong calendar week), `5eaf77b` (`startOf('week')` with non-Sunday start), `f00db36` (`yearStart` support), `44b0936` (da first week of year), +2 more.
- **Look for:**
  - Week logic that hard-codes Sunday/Monday or Jan 1 instead of reading `$locale().weekStart` / `yearStart`.
  - Tests for the last/first 7 days of a year, and for at least one Monday-start and one Saturday-start locale.

#### CAL-3 Be explicit about 0-based vs 1-based month (and index) conventions at every boundary
- **Why:** JS months are 0-based, user-facing tokens and object input are often 1-based; mixing them shifted results by a month. Evidence: `fa2ec7f` (month index from `indexOf`), `f95ac15` (objectSupport month treated as 1-based).
- **Look for:**
  - `indexOf(...)` results used as month numbers; `± 1` near month parsing/formatting; `% 12` wrap logic.
  - Input APIs documenting which convention they accept, with a test at January and December.


### IN — Invalid, null and empty input

#### IN-1 Guard invalid instances before calling platform APIs or producing output
- **Why:** An Invalid Date flows into `Intl`/`toLocaleString`/`toISOString` and throws `RangeError`, or serializes inconsistently. Evidence: `dad46e6` (`tz()` RangeError on invalid date), `19affc8` (`toJSON` of invalid date), `06f88f4` (invalid-date string not localizable), `755fc8b` (advancedFormat with invalid date).
- **Look for:**
  - New methods/plugin overrides without an early `if (!this.isValid())` path.
  - Return values for invalid input that differ from existing conventions (`null` for JSON, locale `invalidDate` string for format, an invalid instance for manipulation).

#### IN-2 Distinguish `undefined`, `null`, `0`, `''` and empty collections explicitly
- **Why:** Truthiness checks treated `0` as "no argument", `null` crashed on `.constructor`, and empty/one-element arrays fell through. Several were fixed twice. Evidence: `505ce73` (`dayjs(0)` parsed as now), `2ab2fb2` (`null` input), `89bf31c` / `c79e2f5` (objectSupport crashed on `null`), `061aa7e` (getter returned `undefined`/`-0`), `368108b` / `3c2c6ee` (minMax with empty array / null entries).
- **Look for:**
  - `if (!x)` or `x || default` where `0`, `''` or `false` are legitimate.
  - Property access (`obj.constructor`, `arr[0].length`) before a `null` check.
  - Variadic/array APIs: zero args, one arg, empty array, array containing `null`.


### PLG — Plugin composition and shared state

Plugins extend the same prototype; most plugin bugs come from one plugin breaking assumptions another (or core) relies on.

#### PLG-1 Plugin code must not mutate `this` and must not misidentify other plugins' objects
- **Why:** Plugins that call manipulation methods on `this` break when an instance is mutable (BadMutable), and loose type checks made plugins hijack each other's inputs. Evidence: `0b0c6a3` (dayOfYear under BadMutable), `2977438` (weekOfYear under BadMutable), `40ab6d9` (`.diff` under BadMutable), `c9370ea` (objectSupport treated Duration as plain object).
- **Look for:**
  - `this.startOf(...)`, `this.add(...)` inside plugin code where `d(this)` / `clone()` is needed.
  - Type tests like `instanceof Object` or duck typing that also match Duration, Date, arrays or other plugin types.

#### PLG-2 Installation and identity checks must be idempotent and work across module copies
- **Why:** Re-installing a plugin wrapped methods repeatedly (leak), and `instanceof` failed when two copies of the library were loaded. Evidence: `a92eb6c` (install guard), `b8d2e32` (guard fixed again for memory leak), `5f3f878` (`isDayjs` across copies), `2254635` (`$x` overwritten instead of preserved).
- **Look for:**
  - Install/registration code without a once-guard.
  - Identity checks relying solely on `instanceof`.
  - Assignments that replace shared bags (`this.$x = cfg.x || {}`) instead of merging.

#### PLG-3 Overrides must forward every argument and option of the method they wrap
- **Why:** Wrapped constructors/methods that rebuild instances lost locale, strict mode or optional arguments. Evidence: `4f45012` (timezone dropped locale), `66ce23f` / `8035c8a` (customParseFormat locale), `e49eeef` (strict-mode locale undefined), `9544ed2` (`diff` with undefined input).
- **Look for:**
  - `d(x)` re-creations missing `{ locale: this.$L }` (and utc/offset, see TZ-2).
  - Overrides with fewer parameters than the original; `old.call(this, a)` dropping `b, c`.
  - Optional parameters treated as required.


### FMT — Parsing, format tokens and precision

#### FMT-1 Format-token replacers must skip `[escaped]` text and must not swallow unsupported tokens
- **Why:** Plugins and locales that run their own `replace(/TOKENS/g)` corrupted bracketed literals or consumed tokens they don't handle. Evidence: `9279718` (buddhistEra/advancedFormat ignored brackets), `c93c85e` (nl ordinal output not escaped), `8fda602` (`Y` token swallowed in format).
- **Look for:**
  - Token regexes without a leading `\[([^\]]+)]` alternative.
  - Tokens that are prefixes of others (`Y` vs `YYYY`) — order longest first.
  - Locale/ordinal strings re-entering the format pipeline without `[...]`.

#### FMT-2 Parse regexes must be anchored, escape metacharacters and use explicit delimiters
- **Why:** The core parse regex has been patched repeatedly — an unescaped `.`, an over-broad `[^0-9]*`, missing `/` support. Loose patterns accept garbage, and fallbacks to native `Date` parsing differ by browser. Evidence: `64037e6` (unescaped `.`), `bfdab5c` (over-broad delimiter), `db2b6a5`, `231790d` (`/` separators), `70c1239`, `877b1c1`, `e02ae82` (iOS Safari parse).
- **Look for:**
  - Unescaped `.`, `[^…]*` catch-alls, missing `^…$`.
  - A table of accepted *and rejected* inputs in tests for any regex change.
  - Inputs falling through to `new Date(string)` (engine-dependent).

#### FMT-3 Round once, at the output precision, never per component
- **Why:** Rounding sub-components and then summing (or rounding too early) produced float noise and wrong outputs; the same Duration line was changed back and forth. Evidence: `a9d7d03` / `890a17a` (ISO duration seconds rounding), `40bea40` (relativeTime `Math.round`), `b07182b` (UTC offset rounding).
- **Look for:**
  - `Math.round/floor` applied before aggregation; floats in millisecond fields.
  - Tests with `.5`, sub-millisecond and negative values.


### LOC — Locale data contract

About a third of all fix commits touch only locale files; most are a locale missing part of the expected shape.

#### LOC-1 Every new or changed locale must implement the full locale contract with correctly typed values
- **Why:** Locales shipped without `relativeTime`, `ordinal`, `meridiem`, `weekStart`/`yearStart` or with the wrong value type (array vs function), producing English fallbacks or wrong weeks. Evidence: `9d2b6a1` (km meridiem), `1d8746c` (be relativeTime), `361be5c` (ar meridiem), `dd192a7` (fr ordinal), `44b0936` (da yearStart), `b6599d3` (months as array or function), +120 more locale-only fixes.
- **Look for:**
  - Keys present in the reference locale (`en` + an existing complete locale) but missing in the new one.
  - `ordinal` returns wrapped in `[...]` (see FMT-1); `months` accepts the `(date, format)` function form where grammar requires it.
  - A locale test covering format, relative time and week start.

#### LOC-2 Unknown or partial locale input must fall back safely without clobbering existing state
- **Why:** Setting an unsupported locale replaced the current one with `undefined`, instance locale changes mutated the original, and `updateLocale` replaced nested objects wholesale. Evidence: `4868715` (unsupported locale fallback), `78ec173` (`.locale()` with unknown name), `84597c9` (instance locale mutation), `99691c5` (updateLocale shallow merge).
- **Look for:**
  - Setters that assign the result of a lookup without checking it.
  - Shallow `Object.assign`/assignment of nested config (`relativeTime`, `formats`).
  - Methods documented as immutable that modify `this`.


### API — Public types, packaging and hot paths

#### API-1 Keep type declarations in lockstep with runtime behavior; narrowing or removing public types is breaking
- **Why:** Many fixes are type files catching up with runtime (nullable returns, optional params), and two type changes had to be rolled back because they broke users. Evidence: `b817098` (revert removed Duration types), `b342bd3` (rollback of narrowed locale type), `62d9042` (min/max can return null), `4d56f3e` / `b87aa0e` (optional params), `b5e40e6` (null/undefined input).
- **Look for:**
  - `src/` behavior changes (new return value, optional arg, null result) without a matching `types/` change.
  - Removed or narrowed exported types without a deprecation step.

#### API-2 Changes to entry points or build output must be checked against every consumer format
- **Why:** `package.json` module entries and builds were reverted or patched after breaking CJS/webpack, ESM type lookup or browser UMD. Evidence: `824dcb8` (revert `module` entry), `23f9f3d` (CJS require in webpack 4), `767017d` (module entry transpilation), `50e3b3c` (types missing from esm build), `d11b5ee` (`process` undefined in browser UMD).
- **Look for:**
  - Edits to `main`/`module`/`exports`/`types` or build scripts; ask how CJS, ESM, bundlers and `<script>` users were verified.
  - Node-only globals (`process`, `Buffer`) in code that ships to browsers.

#### API-3 Keep hot paths free of per-call allocation and repeated work
- **Why:** `format`, `diff` and locale functions run constantly; regexes and lookup objects created per call were measurable overhead. Evidence: `af5e9f0` (regex instantiated inside ar locale functions), `1fe1b1d` (format built full token map each call), `33c80e1` (diff computed every unit).
- **Look for:**
  - Regex literals, object maps or closures created inside frequently called functions.
  - Computing all variants when only the requested one is needed.


### REG — Fix-of-a-fix regressions

#### REG-1 Before changing a line that a previous fix touched, read that fix and keep its case passing
- **Why:** Several bugs were "fixed" by reverting an earlier fix's behavior, re-opening the original bug. Evidence: `d0e6738` → `b575c81` (zero-offset UTC rule flipped), `a9d7d03` ↔ `890a17a` (duration rounding), `a92eb6c` → `b8d2e32` (plugin install guard), `89bf31c` → `c79e2f5` (null check), `368108b` → `3c2c6ee` (minMax empty input).
- **Look for:**
  - Diffs that modify lines whose `git log -L` / blame shows a recent `fix:` commit; ask whether that fix's test still exists and passes.
  - Fixes that change behavior without adding a regression test named after the issue.
