"""Installed-software discovery contract."""
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, NamedTuple, Sequence, Set, Union


class Installed(NamedTuple):
    source: str
    name: str
    versions: List[str]   # may be empty — version is best-effort


Sources = Union[str, Iterable[str]]


@dataclass
class ScanContext:
    """Shared state for one scan. Sources run in registry order; earlier ones publish
    facts that later ones read. Signals then read ``entries`` (inventory ∪ installed)."""
    home: Path
    cask_owned_apps: Set[str] = field(default_factory=set)   # filled by brew, read by apps
    claimed_bins: Set[str] = field(default_factory=set)      # filled by pipx/uv, read by bins
    entries: Sequence[str] = ()                              # set before signals run
    # Source id → first failure cause. A failed source may still yield what it could read,
    # but scan never archives from it (see scan.hold_failed).
    failures: Dict[str, str] = field(default_factory=dict)
    # Failed source id → source ids whose *new* names cannot be trusted while it fails
    # (pipx/uv shims show up in ~/.local/bin; an unreadable Caskroom lets cask apps through).
    blocks: Dict[str, Set[str]] = field(default_factory=dict)

    def fail(self, sources: Sources, cause: str, blocks: Iterable[str] = ()) -> None:
        for source in ([sources] if isinstance(sources, str) else sources):
            self.failures.setdefault(source, cause)
            self.blocks.setdefault(source, set()).update(blocks)


def run_tool(ctx: ScanContext, sources: Sources, args: List[str], *,
             timeout: int = 60, blocks: Iterable[str] = ()) -> str:
    """Run a listing command; record a failure on ``ctx`` unless it exits 0.

    Returns stdout even on a non-zero exit, so callers can still add what parses.
    A missing tool is recorded too: scan ignores failures of sources that had no rows.
    """
    cmd = ' '.join(args)
    if not shutil.which(args[0]):
        ctx.fail(sources, f'{args[0]} not found on PATH', blocks)
        return ''
    try:
        proc = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        ctx.fail(sources, f'`{cmd}` timed out after {timeout}s', blocks)
        return ''
    except OSError as e:
        ctx.fail(sources, f'`{cmd}` could not run ({e.strerror or e})', blocks)
        return ''
    if proc.returncode != 0:
        ctx.fail(sources, f'`{cmd}` exited {proc.returncode}', blocks)
    return proc.stdout or ''


def list_dir(ctx: ScanContext, sources: Sources, path: Path,
             required: bool = True) -> List[Path]:
    """Sorted directory entries. Missing (when required) or unreadable → recorded failure."""
    try:
        return sorted(path.iterdir())
    except FileNotFoundError:
        if required:
            ctx.fail(sources, f'{path} not found')
    except OSError as e:
        ctx.fail(sources, f'{path} unreadable ({e.strerror or e})')
    return []

# A source is any callable: discover(ctx: ScanContext) -> Iterable[Installed]
