# `vole uninstall` — source-specific uninstallers

- **Task ID:** `cli-uninstall`
- **Status:** done
- **Related:** sources registry, `drop` / `purge`, DROP CANDIDATES, `versions.json` source id

## Problem

Vole tells you what to drop or keep, but uninstalling is still a manual, source-by-source
chore (`brew uninstall`, `pipx uninstall`, drag `.app` to Trash, …). After a DROP CANDIDATE
or a intentional cleanup, the user leaves the CLI to remove the bits from the machine.
That gap is large and easy to get wrong (wrong formula name, cask vs formula, leftover
shims).

## Goal

A high-level **`vole uninstall NAME`** that:

1. Resolves the install **source** from `versions.json`.
2. Asks once, showing the exact command, then runs the **source's own uninstaller** (brew,
   pipx, cargo, …) without its prompt. Sources with no clean uninstall get a one-line hint.
3. Archives the entry as a user decision after success.

```text
$ vole uninstall ripgrep
Run `brew uninstall ripgrep`? [y/N] y
…
ripgrep → uninstalled, archived in dropped.json
```

## Open questions

| # | Topic | Status | Decision |
|---|--------|--------|----------|
| 1 | Command name? | locked | Both: new `vole uninstall` for the machine, `drop` keeps its current inventory-only meaning. No rename |
| 2 | Relation to `drop` / `purge`? | locked | `uninstall` = machine uninstall: call the uninstall function of the entry's source, which delegates to that source's own tool. `drop` (archive, sticky) and `purge` (erase the inventory row) stay inventory-only. Whether uninstall also archives the entry: 11 |
| 3 | Source coverage (v1)? | locked | Sources with a CLI uninstall: brew formula / cask, pipx, uv, cargo, npm, yarn, pnpm, mise, asdf, ollama. Any other source → refuse with a clear message |
| 4 | Dry-run? | locked | No `--dry-run`: the confirmation prompt (12) shows the exact command first, and answering no changes nothing |
| 5 | Failure / partial uninstall? | locked | Inventory changes only after the source's uninstall succeeds. On failure, report the tool's error and change nothing in the inventory; vole does not try to repair machine state |
| 6 | Where does the source come from? | locked | The `versions.json` row only: the source must be known before any uninstaller runs. No row (manual `add`, or not seen by the last scan) → refuse. The `source` stored on dropped entries is not used |
| 7 | Sources without a clear uninstall (apps, Steam, bins, …)? | locked | Refuse with a one-line hint on how to uninstall it by hand (e.g. move the `.app` to the Trash, remove it in Steam). Guide the fix, don't explain why. Known gap: a `.pkg` cask's app that shows up as an `app` entry gets the app hint, though `brew uninstall --cask` is the right way |
| 8 | Undo? | locked | Unchanged. `vole undo` restores only the inventory and cannot reinstall, so it is of little use after an uninstall; no special handling or warning |
| 9 | Uninstalling a package manager itself? | locked | Rare on purpose; usually a move to another manager. If the entry is a manager that still has rows in `versions.json` (e.g. `pipx`, `uv`, `ollama`, `go` → `go-install`, Steam), refuse and say to uninstall its packages first, naming the command to list them (`vole list SOURCE`). Never remove managed packages silently. Clear enough for an agent to follow step by step. Needs a small map from entry name to source id |
| 10 | Globs? | locked | No. One name per uninstall; globs stay `why` / `keep` only |
| 11 | Archive after a successful uninstall? | locked | Right away, as a user decision (`archived_by: user`, like `drop`), with its source recorded |
| 12 | Confirmation prompt? | locked | vole asks once, showing the exact command; `--force` skips the question. The source's tool must then run without its own prompt (pass its non-interactive flag where it has one): users never confirm twice. Before implementing, check each tool's docs and `--help` for `--force` / `--yes` / `-y` style flags: they hint at a confirmation prompt by default |

## Non-goals

- Not auto-uninstalling DROP CANDIDATES on scan.
- Not renaming `drop` / `dropped.json` / DROP CANDIDATES (OQ 1).
- Not a package-manager GUI or privileged system uninstallers beyond what each source already exposes.

## Implementation (sketch)

- Per source, beside `discover`: the uninstall command (non-interactive), or a one-line manual hint.
- CLI: resolve the name → `versions.json` row (refuse if none) → manager guard (OQ 9) → prompt
  (or `--force`) → run → archive as `drop` does on success; on failure, the tool's error only.
- Split into follow-up tasks per source if the first one shows that is easier.
- First step, per supported source: read the uninstall command's docs / `--help`; note any
  prompt and the flag that skips it (`--force`, `--yes`, `-y`, …) in this doc's Notes.

## Testing

1. **Unit tests (CI).** Mock tool calls as the source tests do (`shutil.which`, `subprocess`).
   - Exact command per source, including its skip-prompt flag.
   - Prompt answered `y` / `n` via stdin; `--force`.
   - Refusals: no versions row, unsupported source (check the hint), manager with packages,
     glob.
   - Failed uninstall leaves the inventory byte-identical; success archives with
     `archived_by: user` and the source.
2. **End-to-end with fake tools (CI).**
   - Small scripts named `brew`, `pipx`, … in a temp dir that record their arguments and
     exit 0 or 1.
   - Run the real CLI with `PATH` limited to that dir and a temp `--data-dir`.
   - Run the tool with stdin closed, so a tool that prompts fails at once instead of hanging.
   - The limited `PATH` also means no test can uninstall real software.
3. **Manual check (once per source, not CI).**
   - On a copy of the data dir (`--data-dir`): install a throwaway package (e.g.
     `brew install hello`, `pipx install pycowsay`, `npm i -g cowsay`), scan, run
     `vole uninstall`, scan again.
   - Confirms the real tool does not prompt, its exit codes, and that the tracked name is the
     one the tool accepts (casks, cargo and mise names can differ).
   - Ask before running it: it changes the machine. Slow ones (cargo compiles, ollama models)
     can be checked on whichever machine already has the tool.

## Done when

- [x] OQs locked; follow-up tasks filed if this stays an epic (not needed: one task).
- [x] At least one source path works end-to-end: one prompt (or `--force`), tool runs without its own prompt, entry archived.
      (Fake tools in CI.)
- [x] Unsupported sources refuse safely; inventory rules vs `drop`/`purge` documented (`docs/commands.md`).
- [x] README / CHANGELOG updated ("What it does / does not" and the Mole paragraph reworded).
- [x] Manual check (Testing, layer 3) on real tools: passed 2026-12-05.

## Notes

- Product language: **drop** = archive / sticky ignore; **purge** = wipe inventory row;
  **uninstall** = remove from the machine, then archive.

### Tool prompts (checked 2026-12-03)

| Source | Command | Own prompt? | Source of truth |
|--------|---------|-------------|-----------------|
| brew formula / cask | `brew uninstall --formula NAME` / `--cask` | No. `--force` exists but means "all versions, ignore errors": not passed | `brew uninstall --help` (local) |
| pipx | `pipx uninstall NAME` | No flag, no prompt | `--help` (local) |
| uv | `uv tool uninstall NAME` | No | `--help` (local) |
| npm | `npm uninstall --global NAME` | No | `--help` (local) |
| mise | `mise uninstall --all --yes NAME` | Can prompt; `--yes` answers it. `--all`: every installed version | `--help` (local) |
| cargo | `cargo uninstall NAME` | No | doc.rust-lang.org |
| yarn 1 | `yarn global remove NAME --non-interactive` | No; flag added to be safe | classic.yarnpkg.com |
| pnpm | `pnpm remove --global NAME` | No. Also removes packages installed in the same group | pnpm.io |
| asdf | `asdf uninstall NAME VERSION`, once per version | No | asdf-vm.com |
| ollama | `ollama rm NAME` | No | CLI help as quoted in guides; no official page found |

cargo, yarn, pnpm, asdf and ollama are not installed on the dev machine: checked from docs only.
Brew's `--force` shows that a `--force` flag does not always mean a prompt.

### Manual check samples

Work on a copy of the data, so the real inventory is untouched:

```sh
T="$(mktemp -d)"; cp ~/.config/vole/*.json "$T"/
# per sample: install it, then
vole --data-dir "$T" scan | grep -A20 NEW     # sample listed, with the expected source
vole --data-dir "$T" uninstall NAME           # one prompt, answer yes
vole --data-dir "$T" scan                     # no errors; NAME not back
```

Pick names that no other source already has: the first source wins a name clash.

| Source | Install | `vole uninstall` name | Notes |
|--------|---------|------------------------|-------|
| brew formula | `brew install hello` | `hello` | |
| brew cask | `brew install --cask itsycal` | `itsycal` | Small menu-bar app |
| pipx | `pipx install pycowsay` | `pycowsay` | Then `vole uninstall pipx` must refuse while it is installed |
| uv | `uv tool install cowsay` | `cowsay` | Different package than the pipx one, to avoid a name clash |
| cargo | `cargo install fd-find` | `fd-find` | Crate name differs from the binary (`fd`); compiles for a minute or two |
| npm | `npm install -g cowsay` | `cowsay` | Clashes with the uv sample: test one at a time |
| yarn 1 | `yarn global add cowsay` | `cowsay` | Only with Yarn 1; skip on Yarn 2+ (no globals) |
| pnpm | `pnpm add -g cowsay` | `cowsay` | May need `pnpm setup` first |
| mise | `mise install yq@4.44.1` | `yq` | Installs without editing config; any tool brew does not also have |
| asdf | `asdf plugin add jq && asdf install jq 1.7.1` | `jq` | Clashes if brew has `jq`; pick another plugin then |
| ollama | `ollama pull all-minilm` | `all-minilm:latest` | ~46 MB |

Refusal hints, no install needed: any app (`vole uninstall Safari`), a Steam game, a file in
`~/.local/bin`, or `go install golang.org/x/example/hello@latest` → `vole uninstall hello`.

