"""Cargo user installs — `cargo install --list`, else `~/.cargo/bin`."""
import re
from typing import Iterable, List

from vole.sources.base import Installed, ScanContext, list_dir, run_tool

# "ripgrep v14.1.0:" or "ripgrep 14.1.0:"
_PKG = re.compile(r'^(\S+)\s+v?([^:]+):\s*$')


def parse_install_list(text: str) -> List[Installed]:
    """One Installed per package; binary lines under a package are ignored."""
    out: List[Installed] = []
    for line in text.splitlines():
        if line[:1].isspace():
            continue
        m = _PKG.match(line)
        if not m:
            continue
        name, ver = m.group(1), m.group(2).strip()
        out.append(Installed('cargo', name, [ver] if ver else []))
    return out


def _from_bin_dir(ctx: ScanContext) -> Iterable[Installed]:
    for f in list_dir(ctx, 'cargo', ctx.home / '.cargo' / 'bin'):
        if not f.exists() or not f.is_file():
            continue
        yield Installed('cargo', f.name, [])


def discover(ctx: ScanContext) -> Iterable[Installed]:
    text = run_tool(ctx, 'cargo', ['cargo', 'install', '--list'])
    if 'cargo' not in ctx.failures:
        yield from parse_install_list(text)
        return
    # Fallback lists binary names, not crates: incomplete by design (failure already recorded).
    yield from _from_bin_dir(ctx)


# `vole uninstall`: commands for one entry (the tool does not prompt).
def uninstall(name: str, versions: List[str]) -> List[List[str]]:
    return [['cargo', 'uninstall', name]]
