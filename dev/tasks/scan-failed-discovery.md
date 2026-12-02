# Failed discovery must not look like an uninstall

- **Task ID:** `scan-failed-discovery`
- **Status:** in_progress
- **Related:** `cli-autoscan`, `cli-undo`, `autoscan-stable-path`, sources registry, ADR-009

## Problem

Sources return an empty list both when nothing is installed and when discovery failed. A write
scan trusts that, archives the entries and exits 0.

Observed with autoscan before 0.4.1: launchd's thin `PATH` hid brew, mise, npm and pipx, and
each collapse archived 44 entries. Manual scans restored them; the next autoscan archived them
again. No `why` / `keep` text was lost. 0.4.1 pins `PATH` in the LaunchAgent, which fixes that
trigger only.

Still reproducible on 0.4.1 (copied inventory, 75 active entries, every run exits 0):

| Simulated failure | Archived | Side effect |
|-------------------|----------|-------------|
| Thin `PATH` | 46 | 2 pipx shims restored as `local-bin` |
| All `brew` commands exit 1 | 41 | |
| All `brew` commands time out | 41 | |
| Only `brew list --cask` exits 1 | 21 | |
| `mise` exits 1 | 3 | |
| `pipx` exits 1 | 1 | 2 pipx shims restored as `local-bin` |
| `npm` exits 1 | 1 | |
| Only `brew list --installed-on-request` exits 1 | 1 | |

Consequences beyond the archive itself:

- `versions.json` is overwritten with the partial result, so the version baseline is lost.
- Autoscan takes no checkpoint, so `vole undo` cannot reverse it. Undoing a later recovery scan
  brings back the collapsed inventory.
- Purging a wrongly archived entry deletes its reason for good.

**Not seen on a Homebrew-installed machine** (checked 2026-12-02): vole 0.4.0, autoscan off, no
LaunchAgent. Scans there only ran from an interactive shell with the full `PATH`. Install method
is not a factor. Step 4 below reproduced the bug there on a copy: a thin `PATH` archived 58 of
84 entries, and the next scan restored them.

Keeping the LaunchAgent current across vole upgrades is a separate task:
`autoscan-stable-path`.

## Goal

A write scan archives an entry only when the source that owns it was read successfully. After a
failed source, its entries and `versions.json` rows are unchanged and the report names the failure.

## Open questions

Do not implement if any row is `open`. Flip to `locked` when the user accepts.

| # | Topic | Status | Decision |
|---|--------|--------|----------|
| 1 | Failure unit? | locked | Source id (`brew-formula` and `brew-cask` fail separately), matching `source` in `versions.json` |
| 2 | Tool not on `PATH`? | locked | Failed if the previous `versions.json` has rows from that source; otherwise simply not in use |
| 3 | Tool really uninstalled (e.g. pipx removed)? | locked | Follows from 2: looks like a failure forever. Keep rows and warn every scan until the user runs `drop`; a stale row is cheaper than a false archive |
| 4 | Non-zero exit with usable output? | locked | Some tools (e.g. `npm ls`) can exit non-zero yet print a valid list. Per source: add what parses, but do not archive from it unless that tool's exit code is known to be benign |
| 5 | Optional commands? | locked | Only the latest tool versions are supported. Every command vole runs is required: any failure is a failure, with no "unsupported" category. Exception: per 2, a failure is ignored when the source had no rows (e.g. Yarn Berry with no globals). Consequence: drop the `uv tool list --output-format=json` attempt; uv 0.13.10 rejects it, so it would always fail. Yarn upgrade: ADR-009 |
| 6 | Partial source output? | locked | Any failed required command marks the source incomplete: add and update, never archive |
| 7 | Dependent sources? | locked | pipx or uv failure → do not add or restore `local-bin` names. An unreadable Caskroom → do not add or restore `app` names |
| 8 | Owner of an entry with no `versions.json` row? | locked | No known source to check. Keep current behavior (archive if absent) only when no source failed |
| 9 | Name found by a lower-priority source while its owner failed? | locked | No relabeling: keep the previous `versions.json` row (source and versions) until the owner succeeds |
| 10 | Filesystem sources (apps, bins, steam, ollama)? | locked | Missing root can mean uninstalled or an unmounted volume. Unreadable (`OSError`) is failed; missing root is failed only if it previously had rows |
| 11 | cargo fallback? | locked | If `cargo` fails, the fallback lists binaries, whose names may differ from crates. Treat fallback results as incomplete |
| 12 | Report and exit code? | locked | `INCOMPLETE` section naming source, cause and number of rows kept. Exit stays 0, autoscan included |
| 13 | Allow the user to accept a missing source in bulk? | locked | Not in v1; `drop` per entry |
| 14 | Checkpoint autoscans? | locked | Changes the shipped "not autoscan" rule in `cli-undo`: only when the run archives something, so routine runs do not evict the 20 frames |

## Non-goals

- Percentage threshold ("abort if N% vanished"): misses small failures, blocks real cleanups.
- Retrying failed tools or repairing the user's `PATH`.
- Detecting wrong but successful tool output.
- Inventory format change: none expected, so no migration.

## Implementation

- `sources/base.py`: let sources record failures on `ScanContext` (source id, cause). Share one
  command helper that checks missing tool, exit code, timeout and parse errors.
- Convert each command-based source; brew needs separate formula and cask results.
- `sources/__init__.py`: `discover_all` returns installed plus failures.
- `scan.py`: carry over rows for failed sources **before** `classify`, so gone, version diff and
  staleness all see them. `classify` stays pure. Apply the dependent-source rule to new and
  restored names.
- Report the failures in `--dry-run` too.

```mermaid
flowchart LR
  D[discover] --> Q{source ok?}
  Q -- yes --> I[use result]
  Q -- no --> K[keep previous rows, warn]
  I --> C[classify]
  K --> C
  C --> W[archive / save]
```

## Done when

- [x] Each row of the failure table above archives 0 entries and makes no false restores.
- [x] `versions.json` rows of a failed source survive, and the report names the source.
- [x] A real uninstall, with its source healthy, is still archived.
- [x] First scan on a machine without the optional tools gives no warnings.
- [x] Unit tests per command-based source: missing tool, non-zero exit, timeout, unusable output.
- [x] Tests pass on current Python and 3.9.
- [ ] Thin-`PATH` check below passes on both a clone and a Homebrew install. Clone: passed
      2026-12-02 (0 archived, round trip byte-identical). Homebrew: pending.
- [x] `dev/README.md` ground rule on archiving, README scan text and CHANGELOG updated.

## Notes

### Checks on the Homebrew-installed machine

Run in zsh, **before** upgrading vole or running `vole autoscan on` / `schedule …`: both can
replace the evidence. Steps 1–3 only read. Step 4 writes only to a temporary copy.

**1. Version and autoscan state**

```sh
V="$(command -v vole)"; echo "$V"; realpath "$V"
"$V" --version
"$V" autoscan
ls -d "$(brew --prefix)"/Cellar/vole/*
```

**2. What launchd runs, and whether it still exists**

```sh
P=~/Library/LaunchAgents/com.ruslanbes.vole.autoscan.plist
if [ -f "$P" ]; then
  plutil -p "$P"
  ls -l "$(/usr/libexec/PlistBuddy -c 'Print :ProgramArguments:0' "$P")"
else
  echo "no plist: autoscan was never enabled, or was turned off"
fi
launchctl print "gui/$(id -u)/com.ruslanbes.vole.autoscan" | grep -E 'state|runs|last exit|PATH'
```

**3. Past runs**

```sh
ls -lT ~/Library/Logs/vole/autoscan.log ~/Library/LaunchAgents/com.ruslanbes.vole.autoscan.plist
grep -nE '^(tracked|NEW|ARCHIVED|RESTORED)' ~/Library/Logs/vole/autoscan.log
```

**4. Reproduce on a copy**

```sh
T="$(mktemp -d)"
cp ~/.config/vole/{software,dropped,versions}.json "$T"/
shasum ~/.config/vole/{software,dropped,versions}.json > "$T/before.sha"
F='^(tracked|NEW|ARCHIVED|RESTORED)'

echo "-- control"
"$V" --data-dir "$T" scan | grep -E "$F"

echo "-- thin PATH, like launchd before 0.4.1"
env -i HOME="$HOME" PATH=/usr/bin:/bin:/usr/sbin:/sbin \
  "$V" --data-dir "$T" scan | grep -E "$F"

echo "-- recovery"
"$V" --data-dir "$T" scan | grep -E "$F"

shasum -c "$T/before.sha"
```

Every `shasum` line must say `OK`. Skip step 4 if `software.json` is missing. If the data directory is not `~/.config/vole`,
substitute it. Step 4's output may contain software names; review it before posting publicly.

| Result | Meaning |
|--------|---------|
| Step 2: pinned file missing | Cellar-path bug confirmed (`autoscan-stable-path`); agent cannot run |
| Step 2: file exists, no `PATH` in plist, step 3 shows `ARCHIVED` | Same collapse as the clone; it went unnoticed |
| Step 2: plist has `PATH` | Enabled with 0.4.1 or later; that trigger is already avoided |
| Step 2: no plist, or step 1 says off | Autoscan is not in use there |
| Step 2: file exists, `runs = 0` | Probably not fired since it was loaded; check step 3 for earlier runs |
| Step 4: thin `PATH` archives entries | Underlying bug is present regardless of install method |
| Step 4: thin `PATH` archives nothing | Unexpected if brew rows exist; record the output and revisit the analysis |
