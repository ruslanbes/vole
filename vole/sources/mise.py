"""mise-managed tools — a name may have several versions."""
from typing import Dict, Iterable, List

from vole.sources.base import Installed, ScanContext, run_tool


def parse_ls(text: str) -> List[Installed]:
    """Parse `mise ls --installed` text: ``name version …`` per line."""
    by: Dict[str, List[str]] = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        name, ver = parts[0], parts[1]
        by.setdefault(name, [])
        if ver not in by[name]:
            by[name].append(ver)
    return [Installed('mise', name, vers) for name, vers in sorted(by.items())]


def discover(ctx: ScanContext) -> Iterable[Installed]:
    yield from parse_ls(run_tool(ctx, 'mise', ['mise', 'ls', '--installed']))


# `vole uninstall`: every installed version; `--yes` answers mise's own prompts.
def uninstall(name: str, versions: List[str]) -> List[List[str]]:
    return [['mise', 'uninstall', '--all', '--yes', name]]
