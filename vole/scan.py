"""Discover → signal → classify → maybe write → print."""
import collections
import datetime
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Set, Tuple, Union

from vole import inventory, paths, versions as versions_mod
from vole.signals import collect_all
from vole.signals.base import Fact
from vole.sources import Discovery, Installed, discover_all


@dataclass
class Report:
    new: List[Tuple[str, str]] = field(default_factory=list)          # (name, source)
    gone: List[str] = field(default_factory=list)
    todo: List[str] = field(default_factory=list)
    kept: List[Tuple[str, str]] = field(default_factory=list)         # (name, keep reason)
    stale: List[Tuple[str, str, str, str]] = field(default_factory=list)  # name, source, version, reason
    resurrected: List[Tuple[str, str]] = field(default_factory=list)  # (name, reason)
    archived_now: List[str] = field(default_factory=list)             # gone → dropped this write scan
    restored_now: List[str] = field(default_factory=list)             # auto-restored this write scan
    v_changed: List[Tuple[str, str, str]] = field(default_factory=list)
    v_added: List[Tuple[str, str]] = field(default_factory=list)
    v_removed: List[Tuple[str, str]] = field(default_factory=list)
    incomplete: List[Tuple[str, str, int]] = field(default_factory=list)  # source, cause, kept

    def versions_moved(self) -> bool:
        return bool(self.v_changed or self.v_added or self.v_removed)

    def empty(self) -> bool:
        return not (self.new or self.gone or self.todo or self.stale or self.resurrected
                    or self.archived_now or self.restored_now or self.versions_moved()
                    or self.incomplete)


def live_newest(facts: List[Fact]) -> str:
    """Newest YYYY-MM-DD among dated facts, or ''."""
    newest = ''
    for fact in facts:
        if fact.date and fact.date > newest:
            newest = fact.date
    return newest


def effective_last_used(stored: str, live: str, today: str = '') -> str:
    """max(stored, live), optionally capped at today."""
    effective = stored if stored >= live else live
    if today and effective > today:
        return today
    return effective


NO_SOURCE = '(no source)'


def hold_failed(found: Discovery, entries: Dict, prev_versions: Dict
                ) -> Tuple[Installed, Set[str], List[Tuple[str, str, int]]]:
    """Make a failed source look as it did on the last scan. Pure.

    Only failures of sources that had rows in ``prev_versions`` count; the rest (a tool that
    is simply not used) are ignored. For each counted source:

    * every previous row is kept, with its previous versions when none were read now —
      even if another source reported the same name (no relabel); ``kept`` counts rows
      that use previous data;
    * names it did read are still added and updated;
    * names from the sources it blocks are not added or restored.

    Returns ``(installed, held, incomplete)``. ``held`` are inventory names with no
    versions row: not archived while any counted source failed.
    """
    had_rows = {row.get('source') for row in prev_versions.values()}
    failed = {src: cause for src, cause in found.failures.items() if src in had_rows}
    if not failed:
        return found.installed, set(), []

    blocked: Set[str] = set()
    for src in failed:
        blocked |= found.blocks.get(src, set())
    installed = {}
    for name, (src, vs) in found.installed.items():
        active = name in entries and entries[name].get('status') != 'dropped'
        if src in blocked and not active:
            continue
        installed[name] = (src, list(vs))

    kept: collections.Counter = collections.Counter()
    for name, row in prev_versions.items():
        src = row.get('source')
        if src not in failed:
            continue
        prev_vs = sorted(row.get('versions') or [])
        cur = installed.get(name)
        if cur is None or cur[0] != src:
            installed[name] = (src, prev_vs)
            kept[src] += 1
        elif not cur[1] and prev_vs:
            installed[name] = (src, prev_vs)
            kept[src] += 1

    held = {name for name, kv in entries.items()
            if kv.get('status') != 'dropped'
            and name not in installed and name not in prev_versions}
    incomplete = [(src, failed[src], kept[src]) for src in sorted(failed)]
    if held:
        incomplete.append((NO_SOURCE, 'kept while other sources failed', len(held)))
    return installed, held, incomplete


def classify(entries: Dict, archived: Dict, installed: Installed,
             facts: Dict[str, List[Fact]], cutoff: str, prev_versions: Dict,
             today: str = '') -> Report:
    """Pure: no I/O. cutoff is YYYY-MM-DD; older effective last-used makes an entry stale."""
    r = Report()

    by_name = inventory.name_sort_key
    for name, (src, _vs) in sorted(installed.items(), key=lambda kv: by_name(kv[0])):
        if name in archived:
            a = archived[name]
            r.resurrected.append((name, 'pruned as dropped (' + a.get('added', '') + '): '
                                        + a.get('why', '')[:70]))
        elif name not in entries:
            r.new.append((name, src))

    for name, kv in sorted(entries.items(), key=lambda kv: by_name(kv[0])):
        status = kv.get('status', '')
        if status == 'dropped':
            if name in installed:
                r.resurrected.append((name, 'marked dropped but still installed'))
            continue
        if name not in installed:
            r.gone.append(name)
            continue
        if kv.get('why', '') in ('', 'TODO'):
            r.todo.append(name)
        kept = kv.get('keep', '')
        if kept:
            r.kept.append((name, kept))
            continue
        flist = facts.get(name, [])
        labels = [f.label for f in flist]
        live = live_newest(flist)
        stored = kv.get('last_used') or ''
        effective = effective_last_used(stored, live, today)
        src, vs = installed[name]
        ver = ', '.join(sorted(vs)) or '-'
        if effective and effective < cutoff:
            r.stale.append((name, src, ver, f'no usage since {effective}'))
        elif not labels and not effective and status == 'active':
            r.stale.append((name, src, ver, 'no usage at all'))

    # versions.json records every installed name; the diff only covers detectable versions,
    # so unversioned installs never show up as "+ (none)" / "- gone".
    prev = {k: sorted(e.get('versions', [])) for k, e in prev_versions.items()
            if e.get('versions')}
    current = {n: sorted(vs) for n, (_s, vs) in installed.items() if vs}
    r.v_changed, r.v_added, r.v_removed = versions_mod.diff(prev, current)
    return r


def apply_held(report: Report, held: Set[str],
               incomplete: List[Tuple[str, str, int]]) -> None:
    """Do not archive held names; record what discovery could not read. Mutates report."""
    report.gone = [n for n in report.gone if n not in held]
    report.incomplete = list(incomplete)


def apply_last_used(entries: Dict, facts: Dict[str, List[Fact]], today: str) -> None:
    """Advance entry last_used when a newer dated signal is seen. Mutates entries."""
    for name, kv in list(entries.items()):
        if kv.get('status') == 'dropped':
            continue
        live = live_newest(facts.get(name, []))
        stored = kv.get('last_used') or ''
        effective = effective_last_used(stored, live, today)
        if effective and effective > stored:
            updated = dict(kv)
            updated['last_used'] = effective
            entries[name] = updated


def apply_auto_moves(entries: Dict, archived: Dict, installed: Installed, report: Report,
                     versions: Dict = None) -> None:
    """Archive gone entries; restore non-sticky dropped that are installed again.

    Mutates entries, archived, and report in place. Call only on write scans.
    ``versions`` is the pre-scan versions.json map (source copied onto archives).
    """
    versions = versions or {}
    for name in list(report.gone):
        if name not in entries:
            continue
        entry = inventory.mark_scan_drop(entries[name])
        entry = inventory.attach_drop_source(entry, name, versions)
        archived[name] = entry
        del entries[name]
        report.archived_now.append(name)
    report.gone = []

    still: List[Tuple[str, str]] = []
    for name, why in report.resurrected:
        if name in archived:
            if inventory.sticky_drop(archived[name]):
                still.append((name, why))
                continue
            entries[name] = inventory.clear_archive_meta(archived[name])
            del archived[name]
            report.restored_now.append(name)
        elif name in entries and entries[name].get('status') == 'dropped':
            if inventory.sticky_drop(entries[name]):
                still.append((name, why))
                continue
            entries[name] = inventory.clear_archive_meta(entries[name])
            report.restored_now.append(name)
        else:
            still.append((name, why))
    report.resurrected = still


def render(r: Report, *, tracked: int, installed: int, write: bool, had_baseline: bool) -> str:
    out = [f'tracked: {tracked}   installed: {installed}']

    def section(title, rows, limit=None):
        out.append('')
        out.append(title)
        shown = rows if limit is None else rows[:limit]
        out.extend(shown)
        if limit is not None and len(rows) > limit:
            out.append(f'  … and {len(rows) - limit} more')

    if r.incomplete:
        section(f'INCOMPLETE — not archived, previous rows kept ({len(r.incomplete)}):',
                [f'  {src:<14} {kept:>4} kept   {cause}' for src, cause, kept in r.incomplete])
    if r.new:
        section(f"NEW — {'stubs added' if write else 'not recorded'} ({len(r.new)}):",
                [f'  {n:<40} {s}' for n, s in r.new], limit=40)
    if r.archived_now:
        section(f'ARCHIVED — no longer installed ({len(r.archived_now)}):',
                [f'  {n}' for n in r.archived_now])
    elif r.gone:
        section(f'NO LONGER INSTALLED ({len(r.gone)}) — will archive on next write scan:',
                [f'  {n}' for n in r.gone])
    if r.restored_now:
        section(f'RESTORED — reinstalled after auto-archive ({len(r.restored_now)}):',
                [f'  {n}' for n in r.restored_now])
    if r.todo:
        section(f'MISSING A REASON ({len(r.todo)}):', [f'  {n}' for n in r.todo], limit=40)
    if r.kept:
        by = collections.Counter(k for _, k in r.kept)
        section(f'KEEP ({len(r.kept)}): '
                + ', '.join(f'{v} {k}' for k, v in sorted(by.items(), key=lambda x: -x[1])), [])
    if not had_baseline:
        section(f'VERSIONS: baseline recorded, {installed} entries'
                + ('' if write else ' — not written (--dry-run)'), [])
    elif r.versions_moved():
        n = len(r.v_changed) + len(r.v_added) + len(r.v_removed)
        section(f'VERSIONS ({n} changed since last scan'
                + ('' if write else '; --dry-run, so the baseline is unchanged') + '):',
                [f'  {name:<34} {old}  ->  {newv}' for name, old, newv in r.v_changed]
                + [f'  {name:<34} + {ver}' for name, ver in r.v_added]
                + [f'  {name:<34} - gone (was {old})' for name, old in r.v_removed])
    if r.resurrected:
        section(f'DROPPED BUT PRESENT ({len(r.resurrected)}):',
                [f'  {n:<40} {why}' for n, why in r.resurrected])
    if r.stale:
        section(f'DROP CANDIDATES ({len(r.stale)}):',
                [f'  {n:<28} {ver:<16} {src:<14} {why}'
                 for n, src, ver, why in r.stale])
    if r.empty():
        section('nothing to review.', [])
    return '\n'.join(out) + '\n'


CHECKPOINT_IF_ARCHIVED = 'if-archived'


def run(data_root: Path = None, home: Path = None, months: int = 6,
        write: bool = True, checkpoint: Union[bool, str] = True) -> int:
    """Run a scan.

    ``checkpoint``: ``True`` pushes an undo frame for every write scan, ``False`` never,
    ``CHECKPOINT_IF_ARCHIVED`` only when the scan archives something (autoscan agent).
    """
    data_root = data_root or paths.data_dir()
    home = Path(home or Path.home())
    software = paths.software_path(data_root)
    dropped = paths.dropped_path(data_root)
    vpath = paths.versions_path(data_root)

    undo_frame = None
    if not software.exists():
        if not write:
            print(f'no inventory at {software} — run `vole scan` once (without --dry-run)',
                  file=sys.stderr)
            return 1
        paths.ensure_data_dir(data_root)
        if checkpoint is True:
            from vole import undo
            undo_frame = undo.checkpoint(data_root, 'scan')
        inventory.save(software, {})
        print(f'created {software}', file=sys.stderr)

    try:
        from vole.migrations import apply_pending
        apply_pending(data_root)
        entries = inventory.load(software)
        archived = inventory.load(dropped, missing_ok=True)
        prev_versions = inventory.load(vpath, missing_ok=True)
    except (OSError, ValueError) as e:
        print(f'error: {e}', file=sys.stderr)
        return 1

    # Shape warnings (no dedicated check command) — scan continues.
    shape_problems = (
        inventory.check_apps(entries, software.name)
        + inventory.check_apps(archived, dropped.name)
        + inventory.check_apps(prev_versions, vpath.name, versions_file=True)
    )
    if shape_problems:
        print(f'INVENTORY SHAPE ({len(shape_problems)}):', file=sys.stderr)
        for msg in shape_problems:
            print(f'  {msg}', file=sys.stderr)

    found = discover_all(home)
    installed, held, incomplete = hold_failed(found, entries, prev_versions)
    today = datetime.date.today()
    today_s = today.isoformat()
    cutoff = (today - datetime.timedelta(days=months * 30)).isoformat()
    facts = collect_all(home, list(entries) + list(archived) + list(installed))
    report = classify(entries, archived, installed, facts, cutoff, prev_versions,
                      today=today_s)
    apply_held(report, held, incomplete)

    had_baseline = vpath.exists()
    if write:
        if undo_frame is None and (
                checkpoint is True
                or (checkpoint == CHECKPOINT_IF_ARCHIVED and report.gone)):
            from vole import undo
            label = 'autoscan' if checkpoint == CHECKPOINT_IF_ARCHIVED else 'scan'
            undo_frame = undo.checkpoint(data_root, label)
        apply_auto_moves(entries, archived, installed, report, versions=prev_versions)
        if report.new:
            for name, _src in report.new:
                entries[name] = inventory.stub(today_s)
        apply_last_used(entries, facts, today_s)
        inventory.save(software, entries)
        inventory.save(dropped, archived)
        inventory.save(vpath, {n: {'source': s, 'versions': sorted(vs)}
                               for n, (s, vs) in installed.items()})
        if undo_frame is not None:
            from vole import undo
            undo.discard_if_unchanged(data_root, undo_frame)

    print(render(report, tracked=len(entries), installed=len(installed),
                 write=write, had_baseline=had_baseline), end='')
    return 0
