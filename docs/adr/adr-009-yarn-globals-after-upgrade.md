# ADR-009: Yarn 1 globals after upgrading Yarn

- **Status:** Proposed
- **Date:** 2026-12-02
- **Related:** —

## Context

vole supports only the latest version of each package manager. Yarn global packages exist only
in Yarn 1 (classic); Yarn 2 and later removed them. After upgrading to Yarn 2 or later, Yarn 1
global packages stay on disk, but Yarn can no longer list them.

## Decision

vole lists Yarn global packages only through Yarn itself. After an upgrade to Yarn 2 or later,
vole does not find leftover Yarn 1 global packages. This is intended.

## Alternatives considered

| Option | Why not |
|--------|---------|
| Read Yarn 1's global folder directly | List things that are not really installed |

## Consequences

- Leftover Yarn 1 global packages are invisible to vole. Uninstall them before upgrading, or
  remove them by hand.
- Inventory rows recorded before the upgrade are not archived automatically; vole warns until the
  user drops them.
