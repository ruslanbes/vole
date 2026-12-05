"""Registry of installed-software sources."""
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Set, Tuple

from vole.sources import (
    apps, asdf, bins, brew, cargo, mise, npm_global, ollama, pipx, pnpm_global,
    steam, uv_tool, yarn_global,
)
from vole.sources.base import ScanContext

# Order matters twice: first source wins a name clash, and sources that publish into
# ScanContext (brew, pipx, uv_tool) must run before the ones that read it (apps, bins).
# steam before apps so installed games win the name; apps skips Steam stubs either way.
SOURCES = (
    brew.discover,
    steam.discover,
    apps.discover,
    cargo.discover,
    pipx.discover,
    uv_tool.discover,
    bins.discover,
    npm_global.discover,
    yarn_global.discover,
    pnpm_global.discover,
    mise.discover,
    asdf.discover,
    ollama.discover,
)

Installed = Dict[str, Tuple[str, List[str]]]   # name -> (source, versions)

# `vole uninstall`: source id -> function(name, versions) -> commands to run, in order.
# Each tool must run without its own prompt; vole asks once before running.
UNINSTALLERS: Dict[str, Callable[[str, List[str]], List[List[str]]]] = {
    brew.FORMULA: brew.uninstall_formula,
    brew.CASK: brew.uninstall_cask,
    'cargo': cargo.uninstall,
    'pipx': pipx.uninstall,
    'uv-tool': uv_tool.uninstall,
    'npm-global': npm_global.uninstall,
    'yarn-global': yarn_global.uninstall,
    'pnpm-global': pnpm_global.uninstall,
    'mise': mise.uninstall,
    'asdf': asdf.uninstall,
    'ollama': ollama.uninstall,
}

# Sources with no clean uninstall command: one-line hint (``{name}`` is the entry name).
MANUAL_HINTS: Dict[str, str] = {
    'app': apps.MANUAL_HINT,
    'app-store': apps.MANUAL_HINT,
    'steam': steam.MANUAL_HINT,
    **bins.MANUAL_HINTS,
}

# Entry name (lower case) of a package manager -> the source id whose packages it holds.
# `vole uninstall` refuses to remove a manager while that source still has rows.
MANAGERS: Dict[str, str] = {
    'pipx': 'pipx',
    'uv': 'uv-tool',
    'rust': 'cargo',
    'rustup': 'cargo',
    'node': 'npm-global',
    'yarn': 'yarn-global',
    'pnpm': 'pnpm-global',
    'mise': 'mise',
    'asdf': 'asdf',
    'ollama': 'ollama',
    'go': 'go-install',
    'steam': 'steam',
}


@dataclass
class Discovery:
    """One discovery pass: what was found, and which sources could not be read fully."""
    installed: Installed
    failures: Dict[str, str] = field(default_factory=dict)       # source id -> cause
    blocks: Dict[str, Set[str]] = field(default_factory=dict)    # source id -> dependents


def discover_all(home: Path) -> Discovery:
    """Run every source. First source wins if a name appears twice."""
    ctx = ScanContext(home=home)
    installed: Installed = {}
    for discover in SOURCES:
        for item in discover(ctx):
            if item.name in installed:
                _src, vs = installed[item.name]
                for v in item.versions:
                    if v and v not in vs:
                        vs.append(v)
            else:
                installed[item.name] = (item.source, list(item.versions))
    return Discovery(installed, dict(ctx.failures),
                     {k: set(v) for k, v in ctx.blocks.items() if v})
