# ADR-010: Autoscan schedules are human-readable phrases

- **Status:** Proposed
- **Date:** 2026-12-03
- **Related:** —

## Context

Users set the autoscan schedule from the CLI. launchd, which runs the scans, wants either a fixed
interval in seconds or calendar fields (minute, hour, weekday, day of month). Something has to
translate between what a person types and what launchd needs, and the stored schedule must still
make sense when the user reads it back.

## Decision

A schedule is a short English phrase, such as `weekly` or `every 3 days`.

- The phrase is what the user types, what `vole autoscan schedule` prints, and what vole stores.
  launchd settings are always rebuilt from it, never stored as the source of truth.
- Input ignores case and extra spaces. vole saves one canonical spelling. Phrases it does not
  recognize are refused with examples; vole never guesses.

When adding a phrase:

1. It must map to exactly one launchd interval or one calendar rule, and vole must be able to
   compute its next run.
2. A phrase that is already accepted never changes meaning: stored schedules and existing agents
   depend on it.
3. New options extend the phrase in English (for example `daily at 18:00`) rather than adding
   flags or a second syntax.
4. If the same word could mean both kinds, the named period keeps the clock-time meaning.

## Alternatives considered

| Option | Why not |
|--------|---------|
| cron expressions | Hard to read back; launchd is not cron, so some expressions would not translate |
| launchd keys in config or flags | Exposes the scheduler; meaningless to most users |
| Natural-language date library | Third-party dependency; too permissive to refuse unclear input |

## Consequences

- Only a small set of schedules can be expressed. Something like "weekdays at 18:00" needs new
  grammar first.
- vole picks the times for named periods; changing them later breaks rule 2.
- The word list appears in the parser, the help text, the README and the shell completion, and
  must be kept in sync.
