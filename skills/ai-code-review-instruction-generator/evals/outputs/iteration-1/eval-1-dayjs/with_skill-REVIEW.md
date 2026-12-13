<!--
generated-by: ai-code-review-instruction-generator
analyzed-head: 86949ca09f12ad94762ce676ba9611b44369be44
analyzed-at: 2026-12-13
fix-commits-reviewed: 463   guidelines: 22   categories: 7
format: Claude Code Review REVIEW.md (https://code.claude.com/docs/en/code-review-customize)
Incremental update: fetch_commits.py --since-ref <analyzed-head>, then filter_fix_commits.py --skip-shas-from REVIEW.md
-->

# Review instructions

These instructions are distilled from this repository's own bug-fix history. Every item under
"Always check" is a class of mistake that has shipped here before. Each one names the fix commits
that prove it (`git show <sha>`) and says what to inspect in a diff. When you report a finding
based on an item, cite its ID (e.g. `TZ-2`).

## What Important means here

Reserve Important for changes that would reintroduce one of the failure classes under "Always
check": results that depend on the host time zone or DST, lost UTC/timezone/locale state after an
operation, crashes or wrong output on `null` / `undefined` / `0` / invalid input, mutation of the
receiver (breaks the `badMutable` plugin and immutability), plugins that clobber each other's
prototype overrides, parse/format regex changes that silently accept or reject different strings,
`types/` out of sync with runtime, and package entry-point or bundle breakage. Style, naming and
refactoring suggestions are Nit at most.

## Cap the nits

Report at most five Nits per review.

## Do not report

- Wording, spelling or translation choices inside `src/locale/*.js` (month names, relative-time
  phrases, capitalization). These are native-speaker calls; only flag locale changes that break the
  locale contract (see `LOC-*`).
- Build output and generated paths: `/esm`, `/locale`, `/plugin`, `/dayjs.min.js`, `/index.d.ts`,
  `locale.json`, `coverage/`, and `package-lock.json`.
- `CHANGELOG.md` and release/semantic-release commits.
- Anything CI already enforces: ESLint, Prettier formatting, the 100% line-coverage threshold.
- Doc typos under `docs/` unless they document wrong API behavior.

## Always check

| ID prefix | Category | Items |
|---|---|---|
| `TZ` | Time zone, DST and UTC mode | 4 |
| `INV` | Null, invalid and calendar-boundary input | 3 |
| `PARSE` | Parse and format regexes and tokens | 4 |
| `PLUG` | Plugin composition and instance state | 3 |
| `LOC` | Locale contract | 3 |
| `NUM` | Numeric precision and unit conversion | 2 |
| `API` | Public types, compatibility and packaging | 3 |

### TZ — Time zone, DST and UTC mode

The largest and most repeated family here: `utc`, `timezone` and core `add`/`diff` have been fixed
over and over because offsets were taken from the wrong moment or the wrong zone.

#### TZ-1 Derive offsets from the instance's own timestamp, never from "now", load time or the host zone
- **Why:** Offsets read from `new Date()`, from a value captured when the plugin was installed, or
  from the host's `getTimezoneOffset()` are wrong whenever the instance is on the other side of a
  DST transition or the host is in a different zone. Evidence: `e27ee80` (`.tz()` offset used host
  DST), `27d1c50` (`valueOf` used current-time offset), `3d73543` (local offset captured once at
  load), `71bed15` (`d().utcOffset()` captured at plugin install), `86cd839` (`add` day via native
  `setDate` across DST), `f8da3fe` (utc `diff` wrong in DST).
- **Look for:**
  - `new Date().getTimezoneOffset()`, `d().utcOffset()` or any offset computed outside the method
    body, in `src/index.js`, `src/plugin/utc`, `src/plugin/timezone`.
  - Offset math that mixes the host offset with a target zone offset instead of computing the zone
    offset for this timestamp (`tzOffset(+date, timezone)` style).
  - Changes to offset/DST logic without new cases in `test/timezone.test.js` /
    `test/plugin/timezone.test.js`, which CI runs under several `TZ=` hosts.

#### TZ-2 Preserve UTC / fixed-offset / timezone mode through every operation that builds a new instance
- **Why:** Methods that rebuild via `toDate()`, `d()`, `format()` round-trips or `new Date()` drop
  `$u`, `$offset` or `$x.$timezone`, so `startOf`, `set`, `fromNow`, week math or object parsing
  silently switch back to local time. Evidence: `eb5fbc4` (timezone `startOf` lost zone), `4141084`
  (utc `startOf`/`endOf`), `28ae070` (`set` month used `toDate()` in UTC mode), `a385d5c` (`fromNow`
  compared UTC instance with local now), `f2e5f32` (isoWeek in UTC mode), `fe90bb6` (objectSupport
  in UTC), +1 more (`f3ef705`).
- **Look for:**
  - New code that creates instances with bare `d()` / `dayjs()` / `new Date()` instead of
    `d.utc()` when `this.$u`, or without re-applying `.tz(this.$x.$timezone, ...)`.
  - `this.toDate()` or `.$d` used for arithmetic in code that may run in UTC or offset mode.
  - A "now" reference (`d()`) in a comparison method that should follow the receiver's mode.

#### TZ-3 Treat a zero offset as a real value, not as "unset"
- **Why:** `0` minutes (UTC) has been confused with "no offset" in truthiness checks and
  special-cased inconsistently; one fix added `$offset !== 0 &&` and a later fix removed it again.
  Evidence: `d0e6738` / `b575c81` (back-and-forth on the UTC wrapper condition), `fefdcd4`
  (`utcOffset(0, true)` differed from its clone), `b254964` (`format` treated 0 as missing).
- **Look for:**
  - `if (offset)`, `x || default`, `!Number(offset)` on offsets, hours, minutes or seconds.
  - Different code paths for offset `0` vs non-zero in `utcOffset` / `tz` without tests for both,
    including `keepLocalTime`.
  - Edits to a condition that a recent fix just changed: check `git log -L` on that line.

#### TZ-4 Normalize `Intl` / `toLocaleString` output before doing arithmetic on it
- **Why:** The timezone plugin derives offsets from `Intl.DateTimeFormat` strings; these drop
  milliseconds, give non-integer minute diffs, and vary across ICU versions (hour `24`). Evidence:
  `de31592` (ICU hour 24 vs 0), `b07182b` (unrounded minute offset), `5f446ed` (milliseconds lost),
  `16816a3` (ms restored in the wrong order relative to `utcOffset`).
- **Look for:**
  - Values parsed from `formatToParts` / `toLocaleString` used without rounding, clamping hour 24,
    or restoring `$ms`.
  - Order of `.$set(MS, ...)` vs `.utcOffset(..., true)` in chained conversions.

### INV — Null, invalid and calendar-boundary input

#### INV-1 Distinguish `null`, `undefined`, `0` and empty explicitly in input handling
- **Why:** Truthiness checks turned `dayjs(0)` into now, made `dayjs(null)` throw in objectSupport,
  and returned `undefined` / `NaN` instead of `0` or `null`. Evidence: `505ce73` (`dayjs(0)` parsed
  as now), `2ab2fb2` (null must be invalid), `c79e2f5` / `89bf31c` (null check placed after
  `obj.constructor` access), `3c2c6ee` (minMax `null` args), `368108b` (minMax empty array),
  +5 more (`9544ed2`, `061aa7e`, `252585b`, `8d9a5ae`, `013968f`).
- **Look for:**
  - `!x`, `x || default` on date inputs, numeric components or durations where `0` is valid.
  - Property access (`obj.constructor`, `.length`, `.$u`) before the `null` / `undefined` guard.
  - Variadic / array APIs (`min`, `max`, `diff(input)`) without a defined result for no args, an
    empty array or `null` members.

#### INV-2 Short-circuit invalid instances before formatting or calling throwing platform APIs
- **Why:** An Invalid Date passed into `Intl`, `toISOString` or plugin format code throws
  (`RangeError`) or prints garbage instead of the locale's invalid-date string. Evidence: `dad46e6`
  (`.tz()` RangeError on invalid value), `755fc8b` (advancedFormat on invalid date), `19affc8`
  (`toJSON` must return null when invalid), `06f88f4` (locale invalid-date string), `269a7a9`
  (devHelper warning for invalid `diff` argument).
- **Look for:**
  - New `proto.format` / `proto.tz` / `toISOString` overrides that don't check `this.isValid()` first.
  - `NaN` timestamps flowing into `Intl.DateTimeFormat` or `new Date(...).toISOString()`.

#### INV-3 Handle month length, year rollover and non-Sunday week starts in calendar arithmetic
- **Why:** Setting month/year on the 31st, adding durations across months, and week numbers near
  1 January have all produced wrong dates. Evidence: `d058f4a` (set month on last day of month),
  `fa03689` (`week()` near year end), `344bdc0` (weekYear in January with week 52/53), `79b86db`
  (weekOfYear wrong week number), `5eaf77b` (`startOf('week')` with weekStart != 0), `0e45b0a`
  (weekOfYear ignored locale weekStart).
- **Look for:**
  - Month/year setters or adders that don't clamp the day to `daysInMonth()`.
  - Week/weekYear/isoWeek logic without tests for 29-31 Dec and 1-7 Jan, and for `weekStart`
    1 and 6 and `yearStart` 1 and 4.

### PARSE — Parse and format regexes and tokens

#### PARSE-1 Treat `REGEX_PARSE` and other core parse regexes as high-risk; test accepted and rejected strings
- **Why:** `REGEX_PARSE` in `src/constant.js` has been patched repeatedly, each fix loosening or
  tightening it and breaking another shape (`YYYY`, `2020/9/30`, unescaped `.`, `:` before ms,
  over-greedy delimiter). Evidence: `70c1239` (`YYYY` alone), `231790d` (`/` separator), `64037e6`
  (unescaped `.`), `db2b6a5` (`:` ms separator), `bfdab5c` (over-permissive delimiter), `7dbdd1d`
  (numbers matched as strings), +1 more (`e02ae82`).
- **Look for:**
  - Any edit to `REGEX_PARSE`, `REGEX_FORMAT` or plugin parse regexes: require tests for the new
    shape **and** for strings that must still be rejected or parsed as before.
  - Unescaped `.`, `[^0-9]*` or other catch-all character classes.
  - Regex matching applied to non-string input (numbers, Dates).

#### PARSE-2 Every format-token replacer must honor `[escaped]` text and leave unknown tokens untouched
- **Why:** Token regexes that don't skip bracketed literals, or that match more tokens than they
  handle, corrupt output; locale ordinals that aren't bracketed get re-tokenized by `format`.
  Evidence: `9279718` (advancedFormat / buddhistEra ignored brackets), `c9c0abd` (format escaping),
  `8fda602` (`YYY` consumed instead of preserved; duration relied on core regex), `c93c85e` (nl
  ordinal re-tokenized), `1b95ecd` (en-au ordinal not escaped).
- **Look for:**
  - A `str.replace(/.../g, ...)` in a format plugin whose regex lacks a `\[([^\]]+)]` alternative.
  - Replacer callbacks with a `default:` branch that returns something other than the original match.
  - Plugins reusing core `REGEX_FORMAT` (or vice versa) so a core change alters plugin output.
  - Locale `ordinal` returning letters without `[...]`.

#### PARSE-3 Keep customParseFormat's token, separator, word and offset regexes consistent with each other
- **Why:** Adding a separator or offset form in one regex but not its partner left strings
  unparseable. Evidence: `41b1405` (comma separator, two regexes), `82ef9a3` (underscore in
  `matchWord`), `1138a3f` (`Z` offset), `b56936a` (2-digit offset `+00`).
- **Look for:**
  - Changes to `formattingTokens` without the matching change to `matchWord` (or the reverse) in
    `src/plugin/customParseFormat/index.js`.
  - `matchOffset` edits without the offset-to-minutes function handling every new form.

#### PARSE-4 Define defaults for omitted components and convert 1-based months exactly once
- **Why:** Missing year/month/day defaults and `month - 1` conversions were fixed in a chain of
  follow-ups (`month - 1 || now` treated January as missing). Evidence: `54947cc` → `9884ca5` →
  `ba709ec` → `3cea04d` (customParseFormat defaults, each fixing the previous), `fa2ec7f` (month
  name index off-by-one), `f95ac15` (objectSupport zero-based month).
- **Look for:**
  - `month - 1 || ...`, `(index + 1) % 12` and other expressions where 0 / January is falsy.
  - Parsers building a `Date` from partial input without explicit rules for "year only",
    "year+month", "time only".

### PLUG — Plugin composition and instance state

#### PLUG-1 Plugin prototype overrides must delegate to the previous implementation and coexist with other plugins
- **Why:** Plugins replace `proto.add`, `set`, `diff`, `init`, `parse` and the `dayjs` factory;
  overrides that reinterpret arguments, reset shared fields or rely on `instanceof` broke other
  plugins. Evidence: `c9370ea` (objectSupport hijacked Duration args), `2254635` (`$x` reset wiped
  plugin data), `5f3f878` (`isDayjs` failed across copies), `9544ed2` (utc `diff` override broke on
  missing input), `b8d2e32` / `a92eb6c` (plugin installed repeatedly).
- **Look for:**
  - `proto.X = function` without saving and calling `oldX` for the cases it doesn't own.
  - Type checks via `instanceof Object` / `instanceof Dayjs` where another plugin's object
    (Duration, a second dayjs copy) can arrive.
  - Assignments like `this.$x = ...` or `cfg = {...}` that replace rather than extend shared state.

#### PLUG-2 Never mutate the receiver inside plugins or utils; clone or wrap with `d(this)`
- **Why:** dayjs promises immutability, and the `badMutable` plugin makes `add`/`startOf` mutate;
  internal helpers that call these on `this` corrupt the caller. A clone was removed in one fix and
  re-added in the next. Evidence: `40ab6d9` (monthDiff mutated, after `19e8a7f` removed the clone),
  `2977438` (weekOfYear), `0b0c6a3` (dayOfYear), `fefdcd4` (`utcOffset` mutated `this`).
- **Look for:**
  - `this.startOf(...)`, `this.add(...)`, `a.add(...)` inside plugin/util code without `.clone()`
    or `d(this)`.
  - Removal of `.clone()` / `d(this)` in a refactor or "performance" change.
  - Missing `test/plugin/badMutable.test.js` coverage for a new plugin method.

#### PLUG-3 Carry locale and plugin config (`$L`, `$x`) into internally created instances
- **Why:** Instances built inside plugins fell back to the global/default locale or lost `$x`.
  Evidence: `4f45012` (`.tz()` lost locale), `1c49c83` (Duration ignored global locale), `8035c8a`
  (customParseFormat set an unloaded locale), `0e45b0a` (weekOfYear ignored locale weekStart).
- **Look for:**
  - `d(x)` / `wrapper(...)` calls without `{ locale: this.$L }` or `x: this.$x`.
  - Locale names assigned to `$L` without resolving them through `locale()` / `Ls`.

### LOC — Locale contract

Locale files are mostly content (see "Do not report"), but these mechanism failures recur.

#### LOC-1 Locale functions must implement the core contract for ordinal, meridiem, months and relativeTime
- **Why:** Core calls `ordinal(n, period)`, `meridiem(hour, minute, isLower)`, `months` as array or
  function, and `relativeTime.future/past` as string or function; locales got these wrong in bulk.
  Evidence: `3d31611` (am/pm swapped in 14 Arabic locales), `0a1bd08` (ordinal ignored `period`),
  `0e7ff3d` (meridiem hour boundaries), `b6599d3` / `bf347c3` (months as function), `ef1979c`
  (function `future`/`past`).
- **Look for:**
  - `meridiem` comparisons (`hour > 12` vs `>= 12`), inverted strings, minute-based boundaries.
  - A new locale feature copied across many files: verify one, then check all copies match.
  - Core code reading a locale field that assumes only one of the allowed shapes.

#### LOC-2 New or changed locales must set `weekStart` / `yearStart` to the region's convention
- **Why:** Many locales shipped without `yearStart: 4` / `weekStart: 1`, giving wrong week numbers.
  Evidence: `5c785d5` (pt), `44b0936` (da), `66c5935` (sv), `f3370bd` (fi), `5052515` (ru),
  `1858df8` (de), +3 more.
- **Look for:**
  - A new `src/locale/*.js` without `weekStart` / `yearStart` where ISO-8601 weeks apply.

#### LOC-3 Locale lookups and updates must fall back or merge, never blank out existing data
- **Why:** Unknown locale names reset the global locale, missing relativeTime crashed, and
  `updateLocale` replaced whole nested objects. Evidence: `4868715` (unsupported locale fallback),
  `78ec173` (`.locale()` with unknown name), `0606f42` (relativeTime default for locales lacking
  it), `99691c5` (updateLocale nested merge).
- **Look for:**
  - Assignments to the global `L` or instance `$L` without checking the resolved name is truthy.
  - Plugins reading optional locale fields (`relativeTime`, `formats`, `meridiem`) without an
    English fallback.
  - Shallow assignment where nested locale config (`relativeTime`, `formats`) should be merged.

### NUM — Numeric precision and unit conversion

#### NUM-1 Choose rounding direction and precision explicitly, and round once at the final unit
- **Why:** Fractional inputs and sub-second values produced floats or off-by-one results; the
  duration millisecond rounding was fixed and then fixed again. Evidence: `890a17a` → `a9d7d03`
  (ms rounding in `toISOString`), `800f6c9` (fractional days in `add`), `40bea40` / `cfff1a8`
  (relativeTime rounding and follow-up), `3f5c085` (negative durations need ceil, not floor).
- **Look for:**
  - `Math.floor` on values that can be negative; `Math.ceil` vs `Math.round` in thresholds.
  - Rounding an intermediate value, then adding more fractional parts.
  - Floating-point sums like `ms / 1000` emitted without a final rounding.

#### NUM-2 Don't convert calendar units through fixed millisecond constants when calendar-aware math is needed
- **Why:** Months and years have no fixed length; treating them as `30 * day` or adding a duration
  as raw milliseconds gives wrong dates. Evidence: `3b1060f` (adding Duration ignored days in
  month), `f0a0b54` (`MILLISECONDS_A_MONTH` as 30 days), `f861aca` (Duration add converted to ms),
  `19e8a7f` (monthDiff accuracy).
- **Look for:**
  - `asMilliseconds()` or `MILLISECONDS_A_*` used to move a date by months/years.
  - New unit constants in `src/constant.js` or the duration plugin not derived consistently.

### API — Public types, compatibility and packaging

#### API-1 Update `types/` in the same change as any runtime signature or return-value change
- **Why:** The `.d.ts` files drift from runtime behavior (nullable returns, optional args, new
  units), and a hotfix was needed for Duration types. Evidence: `62d9042` (min/max can return null,
  after `3c2c6ee`), `855b7b3` (hotfix: Duration add/subtract types), `4d56f3e` (optional `date` in
  `isSame` etc.), `b5e40e6` (`null`/`undefined` in ConfigType), `b87aa0e` (timezone optional
  date), +1 more (`4fbe94a`).
- **Look for:**
  - Changes to `src/index.js` or `src/plugin/<name>/index.js` with no change to `types/index.d.ts`
    or `types/plugin/<name>.d.ts`.
  - New `return null`, new optional parameters or new accepted input types not reflected in types.

#### API-2 Don't narrow or remove public types or exports without a deprecation path
- **Why:** Tightening public types or exports broke users and had to be reverted. Evidence:
  `b342bd3` (rollback of string-literal locale type from `f9f4de7`), `b817098` (revert removed
  Duration types, re-added as `@deprecated`), `b00da1b` (revert default export).
- **Look for:**
  - Removed or renamed exported types; `string` narrowed to a literal union.
  - Prefer adding the stricter type and marking the old one `@deprecated`.

#### API-3 Package entry points and plugin imports must work in every build target (CJS, ESM, UMD)
- **Why:** `package.json` `module` changes broke webpack/CJS consumers several times and were
  reverted; cross-plugin imports and Node globals broke Rollup/UMD bundles. Evidence: `824dcb8`
  (revert `module` entry), `23f9f3d` / `5c5a7a0` (`module` field churn), `0914706` (constant
  exported from a plugin broke the Rollup build), `deecd6a` (plugin importing another plugin's index),
  `d11b5ee` (`process` undefined in browser), +1 more (`50e3b3c`).
- **Look for:**
  - Edits to `main`, `module`, `types`, `exports` in `package.json` or to `build/*.js`.
  - A plugin importing from another plugin's `index.js`; shared helpers belong in `src/constant.js`,
    `src/utils.js` or a plugin `utils.js`.
  - Unguarded `process`, `window`, `require` in `src/`.

<!-- Human-maintained sections below are preserved across regenerations. -->
