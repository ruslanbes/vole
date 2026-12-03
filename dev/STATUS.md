# Status

Last updated: 2026-12-03

## Current focus

No task in progress; `0.4.3` released.

## Active task

_None._

## Blockers

_None._

## Next action

1. Optional next features: `name-fuzzy-match`, sources (sdkman / IntelliJ JDKs), Rosetta detect.

## Session notes

<!-- Handoff context for resuming paused work: state not visible in git or the task docs,
     gotchas, loose ends. Not a history log; shipped work belongs in CHANGELOG.md. -->

- This machine's autoscan agent still pins the repo path (written by the old code), so
  `vole autoscan` warns. Harmless; `vole autoscan on` rewrites it to `~/.local/bin/vole`.
