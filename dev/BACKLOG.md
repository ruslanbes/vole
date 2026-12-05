# Backlog

Flat task list. Status values: `backlog` | `ready` | `in_progress` | `blocked` | `done` | `cancelled`.

On cleanup, move shipped work to [`CHANGELOG.md`](../CHANGELOG.md) and clean the backlog — see [`CLEANUP.md`](CLEANUP.md).

Reorder freely. Cancel by setting status to `cancelled`. Unexpected work becomes a new task with its own ID.

## Format

Each task:

```markdown
## <task-id>
- status: backlog
- parent: <optional-related-task-id>
- blocked_by: <optional-task-id>
- goal: One sentence
- done_when: Observable acceptance criteria
- notes: Optional one-liner
```

Detail lives in `dev/tasks/<task-id>.md` when needed.

---

## cli-uninstall
- status: done
- goal: `vole uninstall NAME` removes software from the machine through its source, then archives it.
- done_when: See `dev/tasks/cli-uninstall.md`.
- notes: OQs locked — `uninstall` (machine, via the source) beside `drop` (inventory only); no rename.

## name-fuzzy-match
- status: backlog
- goal: Auto-resolve unique ≤2-edit name typos; announce assumption.
- done_when: See `dev/tasks/name-fuzzy-match.md`.
- notes: OQs open — after exact/CI; short-name guard; stdlib Levenshtein. Tab 1-edit is separate (shipped).

## detect-rosetta-apps
- status: backlog
- goal: On Apple Silicon, scan flags Intel-only (.app) installs that need Rosetta.
- done_when: See `dev/tasks/detect-rosetta-apps.md`.
- notes: OQs open — Spotlight/lipo; report section; .app only; live-only; arm64 host gate.

## source-sdkman
- status: backlog
- goal: Discover SDKMAN!-managed SDKs (Java, Groovy, Kotlin, …) under `~/.sdkman/candidates`.
- done_when: See `dev/tasks/source-sdkman.md`.
- notes: OQs open — filesystem walk proposed; after asdf for first-wins.

## source-intellij-jdks
- status: backlog
- goal: Discover JDKs installed by IntelliJ’s built-in Download JDK (not SDKMAN).
- done_when: See `dev/tasks/source-intellij-jdks.md`.
- notes: OQs open — likely `~/Library/Java/JavaVirtualMachines/`; skip bundled JBR.
