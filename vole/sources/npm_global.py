"""npm global packages — via --json so @scope/ names survive."""
import json
from typing import Iterable, List

from vole.sources.base import Installed, ScanContext, run_tool


def parse_ls_json(data) -> List[Installed]:
    """Parse `npm ls -g --depth=0 --json` object → Installed list."""
    out: List[Installed] = []
    for name, meta in (data.get('dependencies') or {}).items():
        ver = (meta or {}).get('version', '') or ''
        out.append(Installed('npm-global', name, [ver] if ver else []))
    return out


def discover(ctx: ScanContext) -> Iterable[Installed]:
    # `npm ls` can exit non-zero (e.g. invalid peer deps) yet print a full list: run_tool
    # records the failure, and the parsed packages are still added.
    text = run_tool(ctx, 'npm-global', ['npm', 'ls', '-g', '--depth=0', '--json'])
    if not text.strip():
        if 'npm-global' not in ctx.failures:
            ctx.fail('npm-global', '`npm ls -g` printed nothing')
        return
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, dict):
        ctx.fail('npm-global', '`npm ls -g` printed no usable JSON')
        return
    yield from parse_ls_json(data)


# `vole uninstall`: commands for one entry (the tool does not prompt).
def uninstall(name: str, versions: List[str]) -> List[List[str]]:
    return [['npm', 'uninstall', '--global', name]]
