# Autoscan survives vole upgrades

- **Task ID:** `autoscan-stable-path`
- **Status:** in_progress
- **Related:** `cli-autoscan` (changes its locked OQ 9), `scan-failed-discovery`

## Problem

`vole autoscan on` writes a LaunchAgent plist once. Upgrading vole does not update it, so the agent
can drift away from the installed vole:

- **Pinned Cellar path.** vole follows symlinks when pinning its own path. A Homebrew install
  pins `<prefix>/Cellar/vole/X.Y.Z/bin/vole` instead of `<prefix>/bin/vole`. After
  `brew upgrade vole`, autoscan keeps running the old version. After `brew cleanup` removes that
  folder, launchd cannot start the agent; only `vole autoscan` shows a warning.
- **Plists from before 0.4.1** have no pinned `PATH`, so autoscan still hits the empty-discovery
  collapse described in `scan-failed-discovery`.

In both cases the user must remember to run `vole autoscan on` after upgrading.

Evidence: code reading and a mock Cellar layout. Not yet seen on a real Homebrew install (the one
checked had autoscan off).

## Goal

After upgrading vole, autoscan runs the new version without user action. When the plist on disk is
still out of date, `vole autoscan` says so and names the fix.

## Open questions

Do not implement if any row is `open`. Flip to `locked` when the user accepts.

| # | Topic | Status | Decision |
|---|--------|--------|----------|
| 1 | Which path to pin? | locked | The absolute path vole was started from, without following symlinks (`<prefix>/bin/vole` for Homebrew, `~/.local/bin/vole` for a clone link). Fall back to `which vole`, then `python3 -m vole`, as today. Changes `cli-autoscan` OQ 9, which listed "brew Cellar" |
| 2 | Detect an out-of-date plist? | locked | `vole autoscan` compares the plist on disk with what `on` would write now; if they differ, warn and suggest `vole autoscan on`. Covers a Cellar path, a missing `PATH` and later plist changes with one rule |
| 3 | Rewrite the plist automatically? | locked | No. Status stays read-only; only `on` / `schedule` / `off` touch the agent. An automatic rewrite would repoint the agent at whichever vole ran the check (clone vs Homebrew), and an old or deleted binary cannot fix itself anyway |
| 4 | Homebrew formula changes? | locked | None. Once 1 ships, `<prefix>/bin/vole` follows upgrades; plists written before that are covered by 2. No `post_install` rewrite (see 3) and no caveat |

## Non-goals

- Changing what a scheduled scan does (see `scan-failed-discovery`).
- Detecting other launchd problems, such as a plist that was never loaded.

## Implementation

- `autoscan.resolve_program`: `os.path.abspath` on `argv[0]` / `which vole`, no `resolve()`.
- `autoscan.plist_drift`: read-only comparison of the plist on disk with `build_plist(...)` for
  the current program, data dir, schedule and log. Runs from `status_lines` only while autoscan
  is on and the plist exists. The `PATH` value is checked for presence only: it comes from the
  shell that ran `on`, so comparing it would warn whenever terminals differ.
- Warning reasons: pinned binary missing, a different program, no `PATH`, `HOME` or other keys
  differ.

## Done when

- [x] Enabling from a Homebrew-style symlink pins the link, not the Cellar path.
- [x] `vole autoscan` warns about a plist with a Cellar path or no `PATH`, and stays quiet for a
      current one.
- [ ] Checked on a real Homebrew install: enable, `brew upgrade vole`, `brew cleanup`, agent
      still runs the new version.
- [x] Tests pass on current Python and 3.9.
- [x] CHANGELOG updated; README autoscan text if behavior visible to users changed.

## Notes

On an affected install, `plutil -p ~/Library/LaunchAgents/com.ruslanbes.vole.autoscan.plist`
shows a `ProgramArguments` entry under `Cellar/vole/`.
