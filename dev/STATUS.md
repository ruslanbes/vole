# Status

Last updated: 2026-12-03

## Current focus

No task in progress. `[Unreleased]` has the daily/hourly schedules.

## Active task

_None._

## Blockers

_None._

## Next action

1. Optionally release `0.4.3` (daily/hourly schedules).
2. Optional next features: `name-fuzzy-match`, sources (sdkman / IntelliJ JDKs), Rosetta detect.

## Session notes

<!-- Handoff context for resuming paused work: state not visible in git or the task docs,
     gotchas, loose ends. Not a history log; shipped work belongs in CHANGELOG.md. -->

- Uncommitted: daily/hourly schedules, ADR-010, `cli-uninstall` doc review, cleanup of done
  tasks (formula bump steps moved to `RELEASE.md`).
- This machine's autoscan agent still pins the repo path (written by the old code), so
  `vole autoscan` warns. Harmless; `vole autoscan on` rewrites it to `~/.local/bin/vole`.
