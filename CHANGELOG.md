# Changelog

All notable changes to this project. Format based on [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

## [0.5.0] - 2026-12-05

### Added

- `vole uninstall NAME` runs the uninstall command of the source that installed it (brew, pipx,
  uv, cargo, npm, yarn, pnpm, mise, asdf, ollama) after one confirmation, then archives the entry.

## [0.4.3] - 2026-12-03

### Added

- `vole autoscan schedule hourly` and `daily`.

### Changed

- `vole autoscan` information before the first run.
- `vole autoscan --help` explains `run`.

## [0.4.2] - 2026-12-02

### Fixed

- `scan` no longer archives software when a package manager cannot be read.
- `vole autoscan on` pins Homebrew's `bin/vole` link instead of the versioned Cellar path.

### Changed

- `vole autoscan` pushes an undo checkpoint when a scheduled scan archives something.
- `vole autoscan` detects when the LaunchAgent is out of date and suggests `vole autoscan on`.

## [0.4.1] - 2026-12-01

### Fixed

- `autoscan` LaunchAgent pins `PATH` and `HOME` so Homebrew discovery works under launchd.

## [0.4.0] - 2026-11-24

### Added

- `vole autoscan` — scheduled write-mode scans via a user LaunchAgent (`on` / `off` / `schedule`).
- `why` / `keep` accept quoted `*` / `?` globs for multi-name writes (print matches, then proceed).
- `vole undo` — stack of shadow inventory checkpoints (depth 20) for interactive writes and scan; `--dry-run` shows time + compact diff; `reset` wipes the stack.

### Fixed

- `bin/vole` resolves symlinks so a PATH link (e.g. `~/.local/bin/vole`) still finds the package.
- No-op writes (identical inventory) no longer leave empty undo checkpoints.

## [0.3.3] - 2026-11-09

### Fixed

- zsh completion inserts multi-word names as one shell word (quoted / escaped) so the CLI receives the full name.

## [0.3.2] - 2026-11-09

### Fixed

- zsh completion continues multi-word names after a shared prefix (e.g. `Google\ ` → `Google Docs`).

## [0.3.1] - 2026-11-06

### Fixed

- CI runners pinned to `ubuntu-24.04` so the Python 3.9 still runs.

## [0.3.0] - 2026-11-06

### Added

- Case-insensitive name matching for CLI verbs (exact match first; unique CI match; several hits → `did you mean`). `add` / `list` unchanged.
- zsh Tab completion (`completions/_vole`): subcommands + live inventory names via `vole complete names`; optional 1-edit typo candidates on Tab; `install.sh` installs to `~/.zsh/completions`.

## [0.2.1] - 2026-10-15

### Fixed

- `scan` fixed for pipx source.

## [0.2.0] - 2026-10-13

### Added

- Homebrew install via `brew install ruslanbes/vole/vole`.
- Steam source: installed games.
- Persist `last_used` per inventory entry across scans (only advances on newer dated signals).
- `vole why NAME` — print or set why.
- `vole keep NAME "…"` — set keep (write only).
- `vole get NAME` — show all stored fields for one entry (plus versions row; no scan).
- Inventory migration framework (`vole migrate` / auto on load); each step bumps `format` ([ADR-008](docs/adr/adr-008-inventory-format-versioning.md)).

### Changed

- KEEP header and DROP CANDIDATES wording shortened; shell history also reads bash with a bounded mtime guess for untimestamped lines.
- Active `software.json` entries no longer store `source` (lives on `versions.json`; copied onto dropped at archive time). Inventory format **1→2**. `vole add` no longer takes `--source`.
- `list` and `scan` name lists sort case-insensitively (same order as on-disk inventory).
- Renamed `vole delete` → `vole purge` (permanent remove; `drop` remains archive / sticky ignore).

### Removed

- User-facing `vole edit`; use `why` / `keep` / `drop` / `restore`.

## [0.1.2] - 2026-10-12

### Added

- GitHub Actions test workflow.

### Fixed

- Brew discover unit test no longer fails on Linux CI when resolving the Caskroom.

## [0.1.1] - 2026-10-12

### Added

- GitHub Actions release workflow.

## [0.1.0] - 2026-10-12

### Added

- Initial product version: macOS CLI that scans installed software and records why each piece is there.
- Sources: Homebrew formulae and casks, Applications, cargo, pipx, uv tool, npm/yarn/pnpm globals, asdf, mise, ollama, `~/.local/bin`.
- Usage signals: shell history (zsh, fish), Spotlight last-used, Library app-state mtimes, config-file references.
- Commands: `scan` / `scan --dry-run`, `list`, `edit`, `add`, `restore`, `delete`, `reset`, `--version`.
- Inventory in `~/.config/vole/` (`software.json`, `dropped.json`, `versions.json`).
- Install via `install.sh` (curl or local checkout). Homebrew tap planned separately.
