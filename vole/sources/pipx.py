"""pipx-managed apps — package identity + versions; expose shim names for bins skip."""
import json
from typing import Any, Dict, Iterable, List, Set, Tuple

from vole.sources.base import Installed, ScanContext, run_tool


def parse_list_json(data: Dict[str, Any]) -> Tuple[List[Installed], Set[str]]:
    """Return (installed packages, exposed binary names on PATH)."""
    installed: List[Installed] = []
    shims: Set[str] = set()
    for _venv_name, body in sorted((data.get('venvs') or {}).items()):
        meta = (body or {}).get('metadata') or {}
        main = meta.get('main_package') or {}
        pkg = main.get('package') or ''
        ver = main.get('package_version') or ''
        if pkg:
            installed.append(Installed('pipx', pkg, [ver] if ver else []))
        for app in main.get('apps') or []:
            if app:
                shims.add(app)
        for app in main.get('apps_of_dependencies') or []:
            if app:
                shims.add(app)
    return installed, shims


def collect(ctx: ScanContext) -> Tuple[List[Installed], Set[str]]:
    """Run `pipx list --json`. Empty, with a recorded failure, if pipx is missing or the
    output is unusable — its shims would otherwise pass for local-bin installs."""
    fail = dict(blocks=('local-bin',))
    text = run_tool(ctx, 'pipx', ['pipx', 'list', '--json'], **fail)
    if 'pipx' in ctx.failures and not text.strip():
        return [], set()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, dict):
        ctx.fail('pipx', '`pipx list --json` printed no usable JSON', **fail)
        return [], set()
    return parse_list_json(data)


def discover(ctx: ScanContext) -> Iterable[Installed]:
    items, shims = collect(ctx)
    ctx.claimed_bins |= shims
    yield from items


# `vole uninstall`: commands for one entry (the tool does not prompt).
def uninstall(name: str, versions: List[str]) -> List[List[str]]:
    return [['pipx', 'uninstall', name]]
