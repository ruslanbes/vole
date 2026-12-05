"""asdf-managed runtimes — one entry per plugin, several versions."""
from typing import Dict, Iterable, List

from vole.sources.base import Installed, ScanContext, run_tool


def parse_list(text: str) -> List[Installed]:
    """Parse `asdf list` text: plugin names flush-left, versions indented."""
    by: Dict[str, List[str]] = {}
    current = None
    for line in text.splitlines():
        if not line.strip():
            continue
        if line[:1].isspace():
            if current is None:
                continue
            ver = line.strip().lstrip('*').strip()
            if not ver or ver == 'No versions installed':
                continue
            by.setdefault(current, [])
            if ver not in by[current]:
                by[current].append(ver)
        else:
            current = line.strip()
            by.setdefault(current, [])
    return [Installed('asdf', name, vers) for name, vers in sorted(by.items()) if vers]


def discover(ctx: ScanContext) -> Iterable[Installed]:
    yield from parse_list(run_tool(ctx, 'asdf', ['asdf', 'list']))


# `vole uninstall`: asdf removes one version per command.
def uninstall(name: str, versions: List[str]) -> List[List[str]]:
    return [['asdf', 'uninstall', name, v] for v in versions]
