"""Yarn classic global packages — `yarn global list --json`; Berry is a no-op."""
import json
import re
from typing import Iterable, List, Tuple

from vole.sources.base import Installed, ScanContext, run_tool

# NDJSON info line data: "\"pkg@1.2.3\" has binaries:" or "\"@scope/cli@1.0.0\" has binaries:"
_INFO = re.compile(r'"([^"]+)"\s+has binaries:')


def split_spec(spec: str) -> Tuple[str, str]:
    """Split name@version / @scope/name@version into (name, version)."""
    if spec.startswith('@'):
        # @scope/name@version — version is after the last @
        name, _, ver = spec.rpartition('@')
        return name, ver
    name, _, ver = spec.partition('@')
    return name, ver


def parse_list_ndjson(text: str) -> List[Installed]:
    """Parse Yarn classic `--json` NDJSON stream from `yarn global list`."""
    by = {}
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith('{'):
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if obj.get('type') != 'info':
            continue
        data = obj.get('data') or ''
        if not isinstance(data, str):
            continue
        m = _INFO.search(data)
        if not m:
            continue
        name, ver = split_spec(m.group(1))
        if name:
            by[name] = ver
    return [Installed('yarn-global', name, [ver] if ver else [])
            for name, ver in sorted(by.items())]


def discover(ctx: ScanContext) -> Iterable[Installed]:
    # Yarn 2+ has no globals and fails here; scan ignores that unless yarn rows exist
    # (ADR-009: leftover Yarn 1 globals are not listed after an upgrade).
    text = run_tool(ctx, 'yarn-global', ['yarn', 'global', 'list', '--json', '--depth', '0'])
    yield from parse_list_ndjson(text)


# `vole uninstall`: Yarn 1 has no prompt here; --non-interactive keeps it that way.
def uninstall(name: str, versions: List[str]) -> List[List[str]]:
    return [['yarn', 'global', 'remove', name, '--non-interactive']]
