# Commands

The same commands are in `vole help`; `vole COMMAND --help` shows the options of one command.
`--data-dir DIR` (or `$VOLE_DATA_DIR`) points any command at another inventory than
`~/.config/vole/`.

```sh
vole                         # help
vole help                    # same
vole --version               # print version
vole scan                    # scan and save; creates ~/.config/vole/ on first run
vole scan --dry-run          # report only, never writes
vole list [filter]           # table of installed software: version + why
vole get NAME                # all stored fields for one entry (no scan)
vole migrate                 # apply pending inventory format migrations (also auto on load)
vole why NAME                # print why (text only)
vole why NAME "…"            # set why
vole why 'Google*' "…"       # set why on all Google products (* and ?; quote the pattern)
vole keep NAME "…"           # set keep (write only)
vole keep 'Google*' "…"      # set keep on all Google products (quote the pattern)
vole drop NAME               # archive (sticky while still installed)
vole uninstall NAME          # uninstall via its source, then archive (asks first; --force)
vole add NAME [--why …] [--keep …]  # create, or restore from dropped and set fields
vole restore NAME            # move from dropped.json back to software.json
vole purge NAME              # permanently remove (asks first; --force to skip)
vole autoscan                # scheduled scan status (on/off, schedule, next run)
vole autoscan on|off         # enable / disable LaunchAgent (default schedule: weekly)
vole autoscan schedule       # print schedule
vole autoscan schedule …     # set schedule and turn on (hourly|daily|weekly|monthly|every N …)
vole autoscan run            # one scheduled scan now (what the LaunchAgent runs)
vole undo                    # restore previous inventory checkpoint (stack depth 20)
vole undo --dry-run          # show what undo would restore
vole reset                   # delete inventory + undo stack (asks first; cannot be undone)
vole complete names [prefix] # inventory names for shell Tab completion
```

## Scan

`vole scan` archives entries that are no longer installed (reason kept in `dropped.json`).
If that software comes back, scan restores it — unless you dropped it yourself with
`vole drop`, which stays sticky while installed. Use `vole restore NAME` to undo a sticky
drop or a bad auto-archive. `why` / `keep` work on archived rows too. Scan also stores a
`last_used` date per entry (advanced only when a newer usage signal is seen) so DROP
CANDIDATES survive shell-history rotation.

If a package manager cannot be read (not on `PATH`, an error, a timeout), scan does not
treat its software as uninstalled: it keeps the previous rows and lists the source under
INCOMPLETE. When you really removed a package manager, `vole drop` its entries.

## Uninstall

`vole uninstall NAME` looks up the source from the last scan, shows the exact command (for
example `brew uninstall --formula jq`), asks once and runs it. On success the entry is archived
like `vole drop`; on failure the inventory is unchanged.

It refuses, with an error and a hint on what to do, when:

- the source has no uninstall command (apps, Steam, `~/go/bin`, `~/.local/bin`): it says how to
  remove it by hand;
- the entry is a package manager that still has packages (e.g. `pipx`): uninstall those first;
- the last scan did not find it: run `vole scan`;
- the name is a glob.

`vole undo` restores the inventory only; it cannot reinstall.

## Autoscan

Scheduled scans (`vole autoscan`) push an undo checkpoint whenever they archive something.
`vole autoscan` warns when the LaunchAgent no longer matches what `vole autoscan on` would
write, for example after upgrading from a version that pinned a Homebrew Cellar path. Run
`vole autoscan on` once to rewrite it; vole never rewrites the agent by itself.

## Globs

`why` / `keep` can use `*` and `?` globs (case-insensitive; no other glob syntax). Quote
the pattern so the shell does not expand it against files (`vole why 'Google*' "…"`).
vole prints the matched names, then writes all of them in one undo step. No match is an error.
Other commands do not expand globs.

## More examples

```sh
vole get jq                                  # every stored field of one entry
vole add manual-bin --why "helper script"    # track something no source finds
vole restore old-tool                        # bring back a dropped entry
vole purge obsolete-thing --force            # forget it entirely, no prompt
```
