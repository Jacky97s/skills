# REVIEW.md

Instructions for Claude Code Review on Day.js. These rules come from about 470 `fix:` / revert
commits in this repo's history. Each section covers a kind of bug that has shipped more than once.
Commit hashes are examples. Look them up with `git show <hash>`.

Day.js is a ~2KB immutable date library. Its API copies Moment.js. The core is `src/index.js`, with
shared regexes and constants in `src/constant.js`. Plugins (`src/plugin/*`) patch `Dayjs.prototype`.
Locales live in `src/locale/*`, and TypeScript types are written by hand in `types/`.

## Severity guide

- **Must fix**: wrong date/time results, a thrown error where Day.js should return an Invalid Date,
  mutation of an existing instance, a broken published entry point or build output, or a type
  definition that rejects valid usage.
- **Should fix**: a behaviour change with no test, a new code path in a plugin that is not covered
  when other plugins are loaded, or a performance regression on hot paths (`format`, `diff`, parse, locale functions).
- **Nit**: wording, style. Linting is handled by ESLint (`npm run lint`), so don't comment on formatting.

---

## 1. Timezone, UTC and DST handling (the largest source of core/plugin fixes)

`src/plugin/timezone`, `src/plugin/utc`, and the `utcOffset`/`$offset`/`$u`/`$x` handling in
`src/index.js` have needed more fixes than any other area (17+ timezone and 15+ utc fixes). Examples:
3d73543, f8da3fe, 86cd839, 28ae070, 27d1c50, 71bed15, b575c81, e27ee80, dad46e6.

Flag:
- **Use of the host machine's timezone** when a specific offset or zone was asked for:
  `new Date().getTimezoneOffset()`, `date.getTimezoneOffset()`, `new Date(localeString)`, or
  `d().utcOffset()` captured once at plugin install time. Each of these has caused DST bugs. For
  example, 27d1c50 replaced `new Date().getTimezoneOffset()` with the instance's own `$d`, and
  e27ee80 replaced host-offset arithmetic with `tzOffset` (Intl `formatToParts`). Ask how the
  result changes when the host is in a different zone or on the other side of a DST change.
- **Offset 0 / UTC edge cases.** Code that treats `offset === 0` the same as "no offset", or that
  sets `$u` from an offset. Fixes have gone back and forth here: d0e6738 changed
  `utc: instance.$offset !== 0 && instance.$u`, and b575c81 reverted it. fefdcd4 fixed
  `.utcOffset(0, true)` giving a different result from its clone. Ask for tests of both `offset 0`
  and `keepLocalTime`.
- **Invalid dates passed into Intl.** `Intl.DateTimeFormat#formatToParts` / `toLocaleString`
  throw a `RangeError` on an invalid Date. Any new Intl call needs an `isValid()` / `NaN` guard.
  e27ee80 shipped without one, and dad46e6 had to fix the regression right after.
- **Rounding of offsets.** Offset maths must round to whole minutes (b07182b, 71bed15). Watch for
  float minutes that come from dividing milliseconds.
- **Lost state when an instance is rebuilt.** When a plugin creates a new instance with `d(...)`
  inside `tz`, `startOf`, etc., it must carry over locale (`{ locale: this.$L }`, 4f45012),
  milliseconds (`$set(MS, this.$ms)`, 5f446ed), `$x.$timezone`, and `$x.$localOffset`.
- **Differences between ICU and Node versions.** For example, hour `24` vs `0` from Intl (de31592).
- **Tests.** `npm test` runs `test/timezone.test.js` and `test/plugin/timezone.test.js` with
  several `TZ` values (Auckland, London, Whitehorse, Paris, New_York). Changes to timezone or utc
  logic need cases that pass under all of them. Tests that only pass in the CI machine's zone are
  not enough. Ask for DST-transition dates, such as spring-forward and fall-back days.

## 2. Plugin interactions and prototype patching

Many fixes were for plugins that broke when another plugin was also loaded. Examples:
objectSupport + duration (c9370ea), badMutable + dayOfYear / weekOfYear / diff (0b0c6a3,
2977438, 40ab6d9), utc + diff (9544ed2), utc + isoWeek (f2e5f32), utc + relativeTime (a385d5c),
utc + objectSupport (fe90bb6).

Flag:
- A plugin that overrides a prototype method (`proto.x = function`) without saving and calling
  the original (`const oldX = proto.x; ... oldX.call(this, ...)`), or that drops arguments when
  forwarding the call.
- Code that assumes `this` is immutable. With `badMutable`, methods like `startOf` change `this`.
  Use `d(this)` / `clone()` before chaining (0b0c6a3).
- Checks that are too broad. For example, `obj instanceof Object` also matches Duration and
  Dayjs instances (c9370ea). Use precise checks and handle `null` first (89bf31c, then c79e2f5
  which fixed the order of the null check).
- Overrides that read `input.$u` / `input.$x` without checking that `input` exists. `diff()`,
  `isSame()` etc. may be called with no argument (9544ed2).
- Changes to how `$x` is set up or copied in the `Dayjs` constructor or `parse`. Plugins rely on
  `$x` being kept across `parse()` (2254635).
- Changes to `dayjs.extend` must keep the "install once" rule (`plugin.$i`) and must not leak
  memory when `extend` is called repeatedly (a92eb6c, b8d2e32).
- `isDayjs` must keep working across copies of the library and different realms (5f3f878 added
  the `$isDayjsObject` marker). Don't go back to `instanceof Dayjs` alone.

## 3. Parsing and format regexes (`src/constant.js`, customParseFormat)

`REGEX_PARSE` and `REGEX_FORMAT` have been patched many times (877b1c1, 231790d, 70c1239, 64037e6,
db2b6a5, bfdab5c, 8fda602). customParseFormat has had 30+ fixes.

Flag:
- Any change to `REGEX_PARSE` / `REGEX_FORMAT`. Check what the new pattern now accepts or rejects.
  Bugs have included an unescaped `.` matching any character (64037e6), `[^0-9]*` being too loose
  (bfdab5c), and `Y{1,4}` eating tokens it can't format (8fda602). Ask for tests of nearby inputs
  that should *not* match, as well as ones that should.
- Parsed strings must still be read as **local** time unless they carry `Z` or an offset. A
  string that is mistakenly read as UTC, or the reverse, is Must fix.
- customParseFormat: changes to meridiem parsing (9e8f8d9, e49eeef), two-digit years (bb5df55),
  separators (41b1405, 82ef9a3), `X`/`x` timestamps (eb087f5, 08adda5), strict mode (db642ac,
  e49eeef), zero-based vs one-based months (fa2ec7f, f95ac15), and locale lookup (8035c8a,
  66ce23f). Ask for tests in strict and non-strict mode.
- `null`, `undefined`, `''`, `NaN`, empty objects and empty arrays must give an Invalid Date (or
  "now" for `undefined`). They must never throw (c79e2f5, 89bf31c, 368108b, 3c2c6ee).
- Formatting output: padding (`YYYY` pads to 4 digits, 00c223b), square-bracket escaping
  (9279718), and the `Z` offset when it is 0 (b254964).

## 4. Duration plugin arithmetic

There have been 21+ fixes in `src/plugin/duration` (f0a0b54, a9d7d03, 890a17a, 3f5c085, 252585b,
fe2301b, 058d624, 3b1060f, 061aa7e).

Flag:
- Floating-point accumulation. Round once at the end, to millisecond precision, not before
  adding (a9d7d03, 890a17a).
- Unit constants. Month = year / 12, not 30 days (f0a0b54). Check any change to `unitToMS`.
- Negative durations and sign handling in `toISOString` / `format` (3f5c085).
- Missing ISO components must become 0, not `NaN` / `undefined` (252585b, 061aa7e).
- Adding a duration to a date must respect calendar months, not fixed milliseconds (3b1060f, f861aca).

## 5. Locales (`src/locale/*`): most fix commits by count

More than 300 fix commits touch only locale files. The same kinds of mistakes keep coming back.

Flag:
- **Changes that flip-flop.** fr ordinal went `''` to `'e'` (8f09834), then back to `''`
  (dd192a7). fa changed from Jalali month names back to Gregorian (95e9458). If a PR reverses an
  earlier locale change, ask for a source (CLDR / Moment.js locale) and a test that pins the
  value. When the PR claims Moment.js behaviour, compare it with moment's locale file.
- **Ordinals that contain letters** must be wrapped in `[...]`, or advancedFormat will read the
  letters as format tokens (nl c93c85e, en-au 1b95ecd).
- **`meridiem` boundaries.** Check the hour comparison at 12 (noon) and 0. ar-* had AM/PM
  swapped (3d31611). Watch for `hour > 12` vs `hour >= 12` and for ignored minutes.
- **`weekStart` / `yearStart`** must match the locale's week rules. Many fixes set `yearStart: 4`
  for ISO-8601 countries (da 44b0936, de, fr, nl, pl, pt, ru, fi, sv, nb). A missing or wrong
  value gives wrong `week()` numbers.
- **relativeTime** keys must cover all of `s m mm h hh d dd M MM y yy` plus `future`/`past`.
  Languages with plural forms or grammatical case need function values (ru/uk/cs, he, sl, lv,
  be). Check spacing and apostrophes (it 9e9f76c).
- **Case and abbreviations** must follow the language's rules: lowercase months/weekdays in fr,
  es, bg, and trailing periods in de monthsShort.
- **Performance.** Don't create regexes or large objects inside locale functions (`preparse`,
  `postformat`, `meridiem`, `relativeTime` functions). Hoist them to module scope (af5e9f0).
- A new locale must follow the existing file template (`dayjs.locale(locale, null, true)` +
  `export default locale`). If it has non-trivial functions such as ordinal, meridiem, or plural
  relativeTime, it should come with a `test/locale/<name>.test.js`. Only about 41 of 143 locales
  have tests, and the untested ones are the ones that flip-flop.

## 6. TypeScript definitions (`types/`, ~50 type fixes)

Types are written by hand and are only checked to exist (`test/plugin/declarations.test.js`).
Nothing compiles them, so they drift from the JS.

Flag:
- A JS change to a public signature (new argument, optional parameter, new return type such as
  `null`) without a matching change in `types/index.d.ts` or `types/plugin/<name>.d.ts`. Examples:
  62d9042 (minMax may return null), 4d56f3e (`isSame` date arg is optional), b87aa0e, a6ebcf2.
- A new plugin without `types/plugin/<name>.d.ts`. The declarations test will fail.
- Types that are narrowed too far. Rollbacks happened after narrowing broke users (b342bd3
  rolled back `LocalePresetType`, b817098 restored removed duration types). Don't remove or
  narrow exported types in a patch release. Mark them `@deprecated` instead.
- Unit unions (`UnitType`, `OpUnitType`, `QUnitType`, `ManipulateType`) need to include short,
  long and plural forms (de49bb1, bfaabe4, d033dfc, 400bc3e).

## 7. Packaging, build and bundle size

Flag:
- Changes to `package.json` `main` / `module` / `types` / `exports`. Adding `"module":
  "esm/index.js"` in 1.10.1 (f63375d) broke users and was reverted in the next release (824dcb8).
  Webpack interop has broken before too (23f9f3d, 767017d, b00da1b "Revert default export").
- Changes to `build/` or the rollup config. Check that plugin and locale UMD builds still work on
  their own. A rollup change once broke the UTC plugin (0914706), and the UMD devHelper build failed
  in browsers (d11b5ee).
- Plugins must import shared values from `../../constant` / `$utils()`. They must not rely on
  bundler behaviour.
- Core size limit: `dayjs.min.js` must stay under **2.99 KB** (`size-limit`). New logic belongs
  in a plugin, not in `src/index.js`, unless it fixes a core bug.

## 8. Immutability and test coverage (core contract)

- Every API except setters on `badMutable` must return a new instance. Flag any code that writes
  to `this.$d`, `this.$L`, `this.$x`, `$offset` or `$u` on an instance it did not just create or
  clone (84597c9, fefdcd4).
- Unsupported locale names must fall back without changing the global locale (4868715, 78ec173).
- `npm test` enforces **100% line coverage**. A bug fix should add a test that fails without the
  fix. For core/timezone fixes, the test should be in a file that runs under several `TZ` values.
  Tests in `test/` usually compare against `moment`, and new tests should do the same where moment
  supports the feature.

## What not to flag

- Changes to `CHANGELOG.md` / `chore(release)` commits. These are generated by semantic-release.
- Docs-only changes in `docs/`, unless they contradict the code.
- Style issues that ESLint or Prettier already enforce.
