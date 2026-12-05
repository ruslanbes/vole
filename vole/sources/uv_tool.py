"""uv tool installs — `uv tool list --show-paths`, with shim names for bins skip."""
import re
from pathlib import Path
from typing import Iterable, List, Set, Tuple

from vole.sources.base import Installed, ScanContext, run_tool

# "ruff v0.3.0" or "ruff v0.3.0 (/path)" or "ruff v0.3.0 (>=1.0)"
_TOOL = re.compile(r'^(\S+)\s+v([^\s(]+)')


def parse_list_text(text: str) -> Tuple[List[Installed], Set[str]]:
    """Parse `uv tool list` / `uv tool list --show-paths` human output."""
    installed: List[Installed] = []
    shims: Set[str] = set()
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip() or line.strip().lower() == 'no tools installed':
            continue
        stripped = line.lstrip()
        if stripped.startswith('-'):
            path = stripped[1:].strip()
            if path:
                shims.add(Path(path).name)
            continue
        m = _TOOL.match(line)
        if not m:
            continue
        name, ver = m.group(1), m.group(2)
        installed.append(Installed('uv-tool', name, [ver] if ver else []))
        # Best-effort when --show-paths is absent: package name often matches the binary.
        shims.add(name)
    return installed, shims


def collect(ctx: ScanContext) -> Tuple[List[Installed], Set[str]]:
    """Run `uv tool list --show-paths`. A failure blocks new local-bin names (uv shims)."""
    text = run_tool(ctx, 'uv-tool', ['uv', 'tool', 'list', '--show-paths'],
                    blocks=('local-bin',))
    # "No tools installed" may go to stderr with empty stdout — that is an empty list.
    return parse_list_text(text)


def discover(ctx: ScanContext) -> Iterable[Installed]:
    items, shims = collect(ctx)
    ctx.claimed_bins |= shims
    yield from items


# `vole uninstall`: commands for one entry (the tool does not prompt).
def uninstall(name: str, versions: List[str]) -> List[List[str]]:
    return [['uv', 'tool', 'uninstall', name]]
