"""Scheduled background scans via a user LaunchAgent (macOS launchd)."""
from __future__ import annotations

import datetime as dt
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from vole import inventory, paths, scan

LABEL = 'com.ruslanbes.vole.autoscan'
DEFAULT_SCHEDULE = 'weekly'
FILE_MODE = inventory.FILE_MODE
DIR_MODE = inventory.DIR_MODE

# Named schedules run at a fixed clock time (launchd StartCalendarInterval). The times are
# an implementation detail, not promised to users. See ADR-010.
NAMED_SCHEDULES: Dict[str, Dict[str, int]] = {
    'hourly': {'Minute': 0},
    'daily': {'Hour': 9, 'Minute': 0},
    'weekly': {'Weekday': 0, 'Hour': 9, 'Minute': 0},   # launchd Weekday 0 = Sunday
    'monthly': {'Day': 1, 'Hour': 9, 'Minute': 0},
}
_SCHEDULE_HELP = ' | '.join(NAMED_SCHEDULES) + ' | every [n] minute(s)|hour(s)|day(s)'
# "every hour" / "every 3 days" — count defaults to 1.
_EVERY = re.compile(r'^every(?:\s+(\d+))?\s+(minutes?|hours?|days?)$', re.I)


class Schedule:
    """Normalized schedule ready for launchd + next-run math."""

    __slots__ = ('phrase', 'kind', 'seconds', 'calendar')

    def __init__(self, phrase: str, kind: str,
                 seconds: Optional[int] = None,
                 calendar: Optional[Dict[str, int]] = None):
        self.phrase = phrase
        self.kind = kind  # 'interval' | 'calendar'
        self.seconds = seconds
        self.calendar = calendar


def parse_schedule(text: str) -> Schedule:
    """Parse a free-form schedule phrase. Raises ValueError with examples on failure."""
    raw = ' '.join((text or '').split())
    if not raw:
        raise ValueError(f'empty schedule — try: {_SCHEDULE_HELP}')
    low = raw.lower()
    if low in NAMED_SCHEDULES:
        return Schedule(low, 'calendar', calendar=dict(NAMED_SCHEDULES[low]))
    m = _EVERY.match(low)
    if not m:
        raise ValueError(f'unrecognized schedule {raw!r} — try: {_SCHEDULE_HELP}')
    n = int(m.group(1) or '1')
    if n < 1:
        raise ValueError(f'schedule count must be ≥ 1 — try: {_SCHEDULE_HELP}')
    unit = m.group(2).lower()
    if unit.startswith('minute'):
        seconds = n * 60
        stem = 'minute'
    elif unit.startswith('hour'):
        seconds = n * 3600
        stem = 'hour'
    else:
        seconds = n * 86400
        stem = 'day'
    phrase = f'every {n} {stem}' + ('' if n == 1 else 's')
    return Schedule(phrase, 'interval', seconds=seconds)


def log_path() -> Path:
    override = os.environ.get('VOLE_AUTOSCAN_LOG')
    if override:
        return Path(override)
    return Path.home() / 'Library' / 'Logs' / 'vole' / 'autoscan.log'


def plist_path() -> Path:
    override = os.environ.get('VOLE_AUTOSCAN_PLIST')
    if override:
        return Path(override)
    return Path.home() / 'Library' / 'LaunchAgents' / f'{LABEL}.plist'


def state_path(data_root=None) -> Path:
    return paths.autoscan_path(data_root)


def default_state(data_root: Path) -> Dict[str, Any]:
    return {
        'enabled': False,
        'schedule': DEFAULT_SCHEDULE,
        'data_dir': str(Path(data_root).resolve()),
        'program': [],
        'last_run': None,
    }


def load_state(data_root=None) -> Dict[str, Any]:
    path = state_path(data_root)
    root = Path(data_root) if data_root is not None else paths.data_dir()
    if not path.exists():
        return default_state(root)
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ValueError(f'{path.name}: not valid autoscan state ({e})') from None
    if not isinstance(data, dict):
        raise ValueError(f'{path.name}: not a vole autoscan state object')
    state = default_state(root)
    state.update(data)
    state['enabled'] = bool(state.get('enabled'))
    if not state.get('schedule'):
        state['schedule'] = DEFAULT_SCHEDULE
    if not state.get('data_dir'):
        state['data_dir'] = str(root.resolve())
    if not isinstance(state.get('program'), list):
        state['program'] = []
    return state


def save_state(state: Dict[str, Any], data_root=None) -> None:
    path = state_path(data_root)
    ordered = {
        'data_dir': state.get('data_dir'),
        'enabled': bool(state.get('enabled')),
        'last_run': state.get('last_run'),
        'program': list(state.get('program') or []),
        'schedule': state.get('schedule') or DEFAULT_SCHEDULE,
    }
    text = json.dumps(ordered, indent=2, ensure_ascii=False) + '\n'
    try:
        if path.read_text(encoding='utf-8') == text:
            if path.stat().st_mode & 0o077:
                os.chmod(path, FILE_MODE)
            return
    except (OSError, UnicodeDecodeError):
        pass
    path.parent.mkdir(mode=DIR_MODE, parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, FILE_MODE)
        os.fchmod(fd, FILE_MODE)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(text)
        os.replace(tmp, path)
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def resolve_program() -> List[str]:
    """Absolute argv prefix that launches this vole install.

    Symlinks are kept, not followed: Homebrew's ``<prefix>/bin/vole`` points into a
    versioned Cellar folder, and pinning the link lets the agent follow ``brew upgrade``.
    """
    argv0 = Path(os.path.abspath(os.path.expanduser(sys.argv[0])))
    if argv0.name == 'vole' and argv0.is_file():
        return [str(argv0)]
    which = shutil.which('vole')
    if which:
        return [os.path.abspath(which)]
    return [sys.executable, '-m', 'vole']


def _parse_last_run(value) -> Optional[dt.datetime]:
    if not value:
        return None
    try:
        parsed = dt.datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.astimezone()
    return parsed


def next_run_after(sched: Schedule, last_run: Optional[dt.datetime],
                   now: Optional[dt.datetime] = None) -> Optional[dt.datetime]:
    """Next fire time, or None for an interval schedule that has not run yet.

    launchd counts intervals from when it loaded the agent (and again after each login), which
    vole cannot see; only a recorded run gives a reliable base.
    """
    now = now or dt.datetime.now().astimezone()
    if now.tzinfo is None:
        now = now.astimezone()
    if sched.kind == 'interval':
        assert sched.seconds is not None
        if last_run is None:
            return None
        base = last_run if last_run.tzinfo else last_run.astimezone()
        step = dt.timedelta(seconds=sched.seconds)
        nxt = base + step
        if nxt <= now:
            nxt += step * ((now - nxt) // step + 1)
        return nxt
    assert sched.calendar is not None
    return _next_calendar(sched.calendar, now)


def _next_calendar(cal: Dict[str, int], now: dt.datetime) -> dt.datetime:
    """First time strictly after ``now`` matching launchd calendar fields, in now's timezone.

    Every rule has ``Minute``; ``Hour`` / ``Weekday`` / ``Day`` narrow it when present.
    Steps one hour at a time, up to ~400 days.
    """
    candidate = now.replace(minute=int(cal.get('Minute', 0)), second=0, microsecond=0)
    hour = dt.timedelta(hours=1)
    if candidate <= now:
        candidate += hour
    for _ in range(400 * 24):
        if _matches(cal, candidate):
            return candidate
        candidate += hour
    return now + dt.timedelta(days=7)


def _matches(cal: Dict[str, int], when: dt.datetime) -> bool:
    if 'Hour' in cal and when.hour != int(cal['Hour']):
        return False
    if 'Weekday' in cal and when.weekday() != _launchd_weekday(cal['Weekday']):
        return False
    if 'Day' in cal and when.day != int(cal['Day']):
        return False
    return True


def _launchd_weekday(value: int) -> int:
    """launchd Weekday 0=Sunday … 6=Saturday → datetime.weekday() Mon=0."""
    return (int(value) - 1) % 7


def agent_path(env_path: Optional[str] = None) -> str:
    """PATH for the LaunchAgent: keep brew/tools visible under launchd's minimal env.

    Pins the enabling shell's PATH (plus common Homebrew prefixes) into the plist so
    ``shutil.which('brew')`` and other discoveries work the same as an interactive scan.
    """
    parts: List[str] = []
    seen = set()

    def _add(entry: str) -> None:
        entry = entry.strip()
        if not entry or entry in seen:
            return
        seen.add(entry)
        parts.append(entry)

    raw = env_path if env_path is not None else os.environ.get('PATH', '')
    for piece in raw.split(':'):
        _add(piece)
    # Always ensure Homebrew + system dirs even if enable ran with a thin PATH.
    for piece in ('/opt/homebrew/bin', '/opt/homebrew/sbin',
                  '/usr/local/bin', '/usr/local/sbin',
                  '/usr/bin', '/bin', '/usr/sbin', '/sbin'):
        _add(piece)
    return ':'.join(parts)


def build_plist(program: List[str], data_dir: Path, sched: Schedule,
                stdout_log: Path, *, path: Optional[str] = None) -> Dict[str, Any]:
    """launchd plist dict (not yet serialized)."""
    args = list(program) + ['--data-dir', str(Path(data_dir).resolve()),
                            'autoscan', 'run']
    plist: Dict[str, Any] = {
        'Label': LABEL,
        'ProgramArguments': args,
        'EnvironmentVariables': {
            'PATH': path if path is not None else agent_path(),
            'HOME': str(Path.home()),
        },
        'RunAtLoad': False,
        'StandardOutPath': str(stdout_log),
        'StandardErrorPath': str(stdout_log),
    }
    if sched.kind == 'interval':
        plist['StartInterval'] = int(sched.seconds)
    else:
        plist['StartCalendarInterval'] = dict(sched.calendar)
    return plist


def write_plist(plist: Dict[str, Any], path: Optional[Path] = None) -> Path:
    path = path or plist_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'wb') as f:
        plistlib.dump(plist, f, sort_keys=False)
    return path


def _launchctl(args: List[str]) -> Tuple[int, str]:
    """Run launchctl; returns (returncode, combined output). Overridable in tests."""
    if os.environ.get('VOLE_AUTOSCAN_SKIP_LAUNCHCTL') == '1':
        return 0, ''
    try:
        proc = subprocess.run(
            ['launchctl', *args],
            capture_output=True, text=True, check=False)
    except FileNotFoundError as e:
        raise OSError('launchctl not found — autoscan requires macOS launchd') from e
    out = ((proc.stdout or '') + (proc.stderr or '')).strip()
    return proc.returncode, out


def agent_domain() -> str:
    return f'gui/{os.getuid()}'


def load_agent(plist: Path) -> None:
    domain = agent_domain()
    # Idempotent: boot out any previous instance, then bootstrap.
    _launchctl(['bootout', f'{domain}/{LABEL}'])
    code, out = _launchctl(['bootstrap', domain, str(plist)])
    if code != 0:
        # Older fallback.
        _launchctl(['unload', str(plist)])
        code2, out2 = _launchctl(['load', str(plist)])
        if code2 != 0:
            raise OSError(out or out2 or f'launchctl bootstrap failed ({code})')


def unload_agent(plist: Optional[Path] = None) -> None:
    path = plist or plist_path()
    domain = agent_domain()
    _launchctl(['bootout', f'{domain}/{LABEL}'])
    _launchctl(['unload', str(path)])


def ensure_log_dir() -> Path:
    path = log_path()
    path.parent.mkdir(mode=DIR_MODE, parents=True, exist_ok=True)
    return path


def enable(data_root: Path, schedule_phrase: Optional[str] = None,
           program: Optional[List[str]] = None) -> Dict[str, Any]:
    """Write state + plist and load the LaunchAgent. Returns updated state."""
    state = load_state(data_root)
    phrase = schedule_phrase or state.get('schedule') or DEFAULT_SCHEDULE
    sched = parse_schedule(phrase)
    prog = list(program) if program is not None else resolve_program()
    data_abs = Path(data_root).resolve()
    log = ensure_log_dir()
    plist = build_plist(prog, data_abs, sched, log)
    write_plist(plist)
    load_agent(plist_path())
    state.update({
        'enabled': True,
        'schedule': sched.phrase,
        'data_dir': str(data_abs),
        'program': prog,
    })
    save_state(state, data_root)
    return state


def disable(data_root: Path) -> Dict[str, Any]:
    """Unload the agent and mark disabled; keep schedule for next on."""
    try:
        unload_agent()
    except OSError:
        pass
    state = load_state(data_root)
    state['enabled'] = False
    save_state(state, data_root)
    return state


def format_local(when: dt.datetime) -> str:
    if when.tzinfo is None:
        when = when.astimezone()
    return when.astimezone().strftime('%Y-%m-%d %H:%M %Z')


def status_lines(data_root: Path, now: Optional[dt.datetime] = None) -> List[str]:
    """Human status lines for `vole autoscan`."""
    state = load_state(data_root)
    enabled = bool(state.get('enabled'))
    phrase = state.get('schedule') or DEFAULT_SCHEDULE
    lines = [
        f"autoscan: {'on' if enabled else 'off'}",
        f'schedule: {phrase}',
    ]
    try:
        sched = parse_schedule(phrase)
    except ValueError:
        sched = None
    if enabled and sched is not None:
        last = _parse_last_run(state.get('last_run'))
        nxt = next_run_after(sched, last, now=now)
        if nxt is None:
            span = phrase[len('every '):] if phrase.startswith('every ') else phrase
            lines.append(f'next:     within {span} (first run not yet recorded)')
        else:
            lines.append(f'next:     {format_local(nxt)}')
        if last is not None:
            lines.append(f'last:     {format_local(last)}')
    agent = plist_path()
    if enabled and sched is not None and agent.exists():
        problems = plist_drift(agent, data_root, sched)
        if problems:
            lines.append('warning: LaunchAgent is out of date — run `vole autoscan on`')
            lines.extend(f'  {p}' for p in problems)
    else:
        prog = state.get('program') or []
        if prog and not Path(prog[0]).exists():
            lines.append(f'warning: pinned vole binary missing: {prog[0]}')
    lines.append(f'log:      {log_path()}')
    return lines


def plist_drift(agent: Path, data_root: Path, sched: Schedule) -> List[str]:
    """Differences between the plist on disk and what ``vole autoscan on`` would write now.

    Read-only. The ``PATH`` value is compared for presence only: it comes from whichever
    shell ran ``on`` and differs between terminals without being wrong.
    """
    try:
        with open(agent, 'rb') as f:
            current = plistlib.load(f)
    except (OSError, plistlib.InvalidFileException, ValueError) as e:
        return [f'cannot read {agent} ({e})']
    if not isinstance(current, dict):
        return [f'{agent} is not a plist dictionary']
    expected = build_plist(resolve_program(), Path(data_root).resolve(), sched,
                           log_path(), path='')
    problems: List[str] = []

    want_prog = expected['ProgramArguments']
    have_prog = current.get('ProgramArguments')
    n = len(want_prog) - 4   # program prefix before --data-dir … autoscan run
    if isinstance(have_prog, list) and have_prog:
        pinned = str(have_prog[0])
        if not Path(pinned).exists():
            problems.append(f'pinned vole binary missing: {pinned}')
        elif have_prog[:-4] != want_prog[:n]:
            problems.append(f"runs {' '.join(map(str, have_prog[:-4]))}, "
                            f"this vole is {' '.join(want_prog[:n])}")
        if have_prog[-4:] != want_prog[n:]:
            problems.append(f"arguments differ: {' '.join(map(str, have_prog[-4:]))}")
    else:
        problems.append('no ProgramArguments')

    env = current.get('EnvironmentVariables')
    env = env if isinstance(env, dict) else {}
    if not env.get('PATH'):
        problems.append('no PATH pinned (written before 0.4.1)')
    if env.get('HOME') != expected['EnvironmentVariables']['HOME']:
        problems.append('HOME differs')

    other = sorted(k for k in set(current) | set(expected)
                   if k not in ('ProgramArguments', 'EnvironmentVariables')
                   and current.get(k) != expected.get(k))
    if other:
        problems.append(f"settings differ: {', '.join(other)}")
    return problems


def record_run(data_root: Path, when: Optional[dt.datetime] = None) -> None:
    state = load_state(data_root)
    when = when or dt.datetime.now().astimezone()
    state['last_run'] = when.isoformat(timespec='seconds')
    save_state(state, data_root)


def run_scheduled(data_root: Path) -> int:
    """Agent entry: write-mode scan, then stamp last_run.

    Pushes an undo checkpoint only when the scan archives something, so routine runs do
    not evict interactive frames.
    """
    code = scan.run(data_root=data_root, months=6, write=True,
                    checkpoint=scan.CHECKPOINT_IF_ARCHIVED)
    record_run(data_root)
    return int(code)
