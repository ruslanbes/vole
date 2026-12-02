# Status

Last updated: 2026-12-02

## Current focus

Verify `0.4.2` on the Homebrew machine, then close `scan-failed-discovery` and `autoscan-stable-path`.

## Active task

`scan-failed-discovery`, `autoscan-stable-path`: implemented and released in `0.4.2`; only the Homebrew checks in their task docs remain.

## Blockers

_None._

## Next action

1. On the Homebrew machine: thin-`PATH` check (`scan-failed-discovery`), then `autoscan on` → upgrade → `brew cleanup` (`autoscan-stable-path`).
2. Optional next features: `name-fuzzy-match`, sources (sdkman / IntelliJ JDKs), Rosetta detect.

## Session notes

<!-- Handoff context for resuming paused work: state not visible in git or the task docs,
     gotchas, loose ends. Not a history log; shipped work belongs in CHANGELOG.md. -->

- Uncommitted: `autoscan run` help text (cli, completion, README, CHANGELOG) and the cleanup of
  done task docs.
- This machine's autoscan agent still pins the repo path (written by the old code), so
  `vole autoscan` warns. Harmless; `vole autoscan on` rewrites it to `~/.local/bin/vole`.
- `brew audit` in the tap refuses to run until `brew trust ruslanbes/vole`.
- `homebrew-formula` is probably done but its doc is stale; close it after the `brew upgrade`
  check on the Homebrew machine.
