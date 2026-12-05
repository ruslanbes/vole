"""pnpm global packages — `pnpm list -g --depth 0 --json`."""
import json
from typing import Any, Dict, Iterable, List, Union

from vole.sources.base import Installed, ScanContext, run_tool


def parse_list_json(data: Union[Dict[str, Any], List[Any]]) -> List[Installed]:
    """Accept pnpm's array-of-projects or a single project/npm-shaped object."""
    projects: List[Dict[str, Any]]
    if isinstance(data, list):
        projects = [p for p in data if isinstance(p, dict)]
    elif isinstance(data, dict):
        projects = [data]
    else:
        return []

    by: Dict[str, str] = {}
    for proj in projects:
        for name, meta in (proj.get('dependencies') or {}).items():
            if not name:
                continue
            ver = ''
            if isinstance(meta, dict):
                ver = (meta.get('version') or '') or ''
            elif isinstance(meta, str):
                ver = meta
            # First mention wins within pnpm output; keep a version if we find one.
            if name not in by or (ver and not by[name]):
                by[name] = ver
    return [Installed('pnpm-global', name, [ver] if ver else [])
            for name, ver in sorted(by.items())]


def discover(ctx: ScanContext) -> Iterable[Installed]:
    text = run_tool(ctx, 'pnpm-global', ['pnpm', 'list', '-g', '--depth', '0', '--json'])
    if not text.strip():
        return
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        ctx.fail('pnpm-global', '`pnpm list -g` printed no usable JSON')
        return
    yield from parse_list_json(data)


# `vole uninstall`: pnpm also removes packages installed together with this one.
def uninstall(name: str, versions: List[str]) -> List[List[str]]:
    return [['pnpm', 'remove', '--global', name]]
