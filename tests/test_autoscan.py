"""Autoscan schedule parsing, next-run, state, and CLI (launchctl mocked)."""
import datetime as dt
import json
import os
import plistlib
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from vole import autoscan, paths
from tests.test_scan import run_vole


class ParseScheduleTests(unittest.TestCase):
    def test_keywords(self):
        w = autoscan.parse_schedule('weekly')
        self.assertEqual(w.phrase, 'weekly')
        self.assertEqual(w.kind, 'calendar')
        self.assertEqual(w.calendar['Weekday'], 0)
        m = autoscan.parse_schedule('Monthly')
        self.assertEqual(m.phrase, 'monthly')
        self.assertEqual(m.calendar['Day'], 1)

    def test_every(self):
        s = autoscan.parse_schedule('every 10 minutes')
        self.assertEqual(s.phrase, 'every 10 minutes')
        self.assertEqual(s.seconds, 600)
        s = autoscan.parse_schedule('every 1 hour')
        self.assertEqual(s.phrase, 'every 1 hour')
        self.assertEqual(s.seconds, 3600)
        s = autoscan.parse_schedule('every hour')
        self.assertEqual(s.phrase, 'every 1 hour')
        self.assertEqual(s.seconds, 3600)
        s = autoscan.parse_schedule('every day')
        self.assertEqual(s.phrase, 'every 1 day')
        self.assertEqual(s.seconds, 86400)
        s = autoscan.parse_schedule('every 3 days')
        self.assertEqual(s.phrase, 'every 3 days')
        self.assertEqual(s.seconds, 3 * 86400)

    def test_refuse(self):
        with self.assertRaises(ValueError):
            autoscan.parse_schedule('tomorrow')
        with self.assertRaises(ValueError):
            autoscan.parse_schedule('every 0 days')
        with self.assertRaises(ValueError):
            autoscan.parse_schedule('')

    def test_named_daily_hourly(self):
        for text, cal in (('daily', {'Hour': 9, 'Minute': 0}), ('  Hourly ', {'Minute': 0})):
            s = autoscan.parse_schedule(text)
            self.assertEqual((s.phrase, s.kind, s.calendar),
                             (text.strip().lower(), 'calendar', cal))
            pl = autoscan.build_plist(['vole'], Path('/data'), s, Path('/log'), path='/usr/bin')
            self.assertEqual(pl['StartCalendarInterval'], cal)
            self.assertNotIn('StartInterval', pl)
        # Interval forms stay intervals and keep their own phrase.
        self.assertEqual(autoscan.parse_schedule('every day').phrase, 'every 1 day')
        self.assertEqual(autoscan.parse_schedule('every hour').kind, 'interval')

    def test_named_table_is_not_shared(self):
        autoscan.parse_schedule('daily').calendar['Hour'] = 0
        self.assertEqual(autoscan.NAMED_SCHEDULES['daily']['Hour'], 9)

    def test_error_lists_every_name(self):
        with self.assertRaises(ValueError) as cm:
            autoscan.parse_schedule('fortnightly')
        for name in autoscan.NAMED_SCHEDULES:
            self.assertIn(name, str(cm.exception))


class NextRunTests(unittest.TestCase):
    def test_interval_never_run_is_unknown(self):
        sched = autoscan.parse_schedule('every 2 hours')
        now = dt.datetime(2026, 11, 10, 12, 0, tzinfo=dt.timezone.utc)
        self.assertIsNone(autoscan.next_run_after(sched, None, now=now))

    def test_interval_skips_missed_runs(self):
        sched = autoscan.parse_schedule('every 2 hours')
        now = dt.datetime(2026, 11, 10, 12, 0, tzinfo=dt.timezone.utc)
        last = now - dt.timedelta(hours=5)
        self.assertEqual(autoscan.next_run_after(sched, last, now=now),
                         last + dt.timedelta(hours=6))

    def _next(self, phrase, *when):
        now = dt.datetime(*when, tzinfo=dt.timezone.utc)
        return autoscan.next_run_after(autoscan.parse_schedule(phrase), None, now=now)

    def test_hourly(self):
        self.assertEqual(self._next('hourly', 2026, 11, 10, 12, 59),
                         dt.datetime(2026, 11, 10, 13, 0, tzinfo=dt.timezone.utc))
        self.assertEqual(self._next('hourly', 2026, 11, 10, 13, 0),
                         dt.datetime(2026, 11, 10, 14, 0, tzinfo=dt.timezone.utc))
        self.assertEqual(self._next('hourly', 2026, 12, 31, 23, 30),
                         dt.datetime(2027, 1, 1, 0, 0, tzinfo=dt.timezone.utc))

    def test_daily(self):
        self.assertEqual(self._next('daily', 2026, 11, 10, 8, 59),
                         dt.datetime(2026, 11, 10, 9, 0, tzinfo=dt.timezone.utc))
        self.assertEqual(self._next('daily', 2026, 11, 10, 9, 0),
                         dt.datetime(2026, 11, 11, 9, 0, tzinfo=dt.timezone.utc))

    def test_weekly_and_monthly_exact(self):
        # 2026-12-06 is a Sunday.
        self.assertEqual(self._next('weekly', 2026, 12, 6, 9, 5),
                         dt.datetime(2026, 12, 13, 9, 0, tzinfo=dt.timezone.utc))
        self.assertEqual(self._next('weekly', 2026, 12, 6, 8, 0),
                         dt.datetime(2026, 12, 6, 9, 0, tzinfo=dt.timezone.utc))
        self.assertEqual(self._next('monthly', 2026, 12, 31, 10, 0),
                         dt.datetime(2027, 1, 1, 9, 0, tzinfo=dt.timezone.utc))

    def test_interval_from_last(self):
        sched = autoscan.parse_schedule('every 1 day')
        now = dt.datetime(2026, 11, 10, 12, 0, tzinfo=dt.timezone.utc)
        last = now - dt.timedelta(hours=6)
        nxt = autoscan.next_run_after(sched, last, now=now)
        self.assertEqual(nxt, last + dt.timedelta(days=1))

    def test_weekly_calendar(self):
        sched = autoscan.parse_schedule('weekly')
        # Wednesday 2026-11-11 → next Sunday 09:00 local-as-given tz
        now = dt.datetime(2026, 11, 11, 15, 0, tzinfo=dt.timezone.utc)
        nxt = autoscan.next_run_after(sched, None, now=now)
        self.assertEqual(nxt.weekday(), 6)  # Sunday
        self.assertEqual((nxt.hour, nxt.minute), (9, 0))
        self.assertGreater(nxt, now)


class StateAndPlistTests(unittest.TestCase):
    def test_save_load_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            state = autoscan.default_state(root)
            state['enabled'] = True
            state['schedule'] = 'every 3 days'
            state['program'] = ['/usr/bin/vole']
            autoscan.save_state(state, root)
            loaded = autoscan.load_state(root)
            self.assertTrue(loaded['enabled'])
            self.assertEqual(loaded['schedule'], 'every 3 days')
            self.assertEqual(loaded['program'], ['/usr/bin/vole'])
            text = paths.autoscan_path(root).read_text(encoding='utf-8')
            autoscan.save_state(loaded, root)
            self.assertEqual(paths.autoscan_path(root).read_text(encoding='utf-8'), text)

    def test_build_plist_interval(self):
        sched = autoscan.parse_schedule('every 10 minutes')
        pl = autoscan.build_plist(
            ['/opt/homebrew/bin/vole'], Path('/tmp/vole-data'), sched,
            Path('/tmp/autoscan.log'), path='/opt/homebrew/bin:/usr/bin:/bin')
        self.assertEqual(pl['Label'], autoscan.LABEL)
        self.assertEqual(pl['StartInterval'], 600)
        self.assertNotIn('StartCalendarInterval', pl)
        self.assertEqual(
            pl['ProgramArguments'],
            ['/opt/homebrew/bin/vole', '--data-dir',
             str(Path('/tmp/vole-data').resolve()),
             'autoscan', 'run'])
        self.assertEqual(pl['EnvironmentVariables']['PATH'],
                         '/opt/homebrew/bin:/usr/bin:/bin')
        self.assertIn('HOME', pl['EnvironmentVariables'])

    def test_build_plist_weekly(self):
        sched = autoscan.parse_schedule('weekly')
        pl = autoscan.build_plist(['vole'], Path('/data'), sched, Path('/log'),
                                  path='/usr/bin:/bin')
        self.assertEqual(pl['StartCalendarInterval']['Weekday'], 0)
        self.assertNotIn('StartInterval', pl)

    def test_agent_path_includes_homebrew(self):
        path = autoscan.agent_path('/usr/bin:/bin')
        self.assertIn('/opt/homebrew/bin', path)
        self.assertTrue(path.startswith('/usr/bin:/bin:'))


class CliAutoscanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        home = Path(self.tmp.name) / 'home'
        self.log = home / 'Library' / 'Logs' / 'vole' / 'autoscan.log'
        self.plist = home / 'Library' / 'LaunchAgents' / f'{autoscan.LABEL}.plist'
        self.env = {
            'VOLE_AUTOSCAN_SKIP_LAUNCHCTL': '1',
            'VOLE_AUTOSCAN_LOG': str(self.log),
            'VOLE_AUTOSCAN_PLIST': str(self.plist),
        }

    def _run(self, *args):
        return run_vole(*args, data_dir=self.d, env=self.env)

    def test_status_off_default(self):
        r = self._run('autoscan')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('autoscan: off', r.stdout)
        self.assertIn('schedule: weekly', r.stdout)

    def test_schedule_print_and_set(self):
        r = self._run('autoscan', 'schedule')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), 'weekly')

        r = self._run('autoscan', 'schedule', 'every', '3', 'days')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('autoscan: on (every 3 days)', r.stdout)
        state = json.loads(paths.autoscan_path(self.d).read_text(encoding='utf-8'))
        self.assertTrue(state['enabled'])
        self.assertEqual(state['schedule'], 'every 3 days')
        self.assertEqual(state['data_dir'], str(self.d.resolve()))
        self.assertTrue(self.plist.exists())

    def test_on_off(self):
        r = self._run('autoscan', 'on')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('autoscan: on (weekly)', r.stdout)
        r = self._run('autoscan')
        self.assertIn('autoscan: on', r.stdout)
        self.assertIn('next:', r.stdout)
        r = self._run('autoscan', 'off')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('autoscan: off', r.stdout)
        state = json.loads(paths.autoscan_path(self.d).read_text(encoding='utf-8'))
        self.assertFalse(state['enabled'])
        self.assertEqual(state['schedule'], 'weekly')

    def test_interval_status_before_first_run(self):
        self._run('autoscan', 'schedule', 'every', '3', 'days')
        r = self._run('autoscan')
        self.assertIn('next:     within 3 days (first run not yet recorded)', r.stdout)

    def test_daily_status(self):
        r = self._run('autoscan', 'schedule', 'daily')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('autoscan: on (daily)', r.stdout)
        r = self._run('autoscan')
        self.assertIn('schedule: daily', r.stdout)
        self.assertRegex(r.stdout, r'next: +\d{4}-\d\d-\d\d 09:00')

    def test_bad_schedule(self):
        r = self._run('autoscan', 'schedule', 'soon')
        self.assertEqual(r.returncode, 1)
        self.assertIn('unrecognized', r.stderr)


class StablePathTests(unittest.TestCase):
    """Pin the Homebrew link, not the Cellar path; flag an out-of-date plist."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        # Homebrew layout: <prefix>/bin/vole -> ../Cellar/vole/1.0/bin/vole
        self.prefix = self.root / 'brew'
        self.cellar_bin = self.prefix / 'Cellar' / 'vole' / '1.0' / 'bin' / 'vole'
        self.cellar_bin.parent.mkdir(parents=True)
        self.cellar_bin.write_text('#!/usr/bin/env python3\n')
        self.link = self.prefix / 'bin' / 'vole'
        self.link.parent.mkdir()
        self.link.symlink_to(Path('..') / 'Cellar' / 'vole' / '1.0' / 'bin' / 'vole')
        self.data = self.root / 'data'
        self.data.mkdir()
        self.plist = self.root / 'agent.plist'
        self.log = self.root / 'autoscan.log'
        env = {'VOLE_AUTOSCAN_PLIST': str(self.plist), 'VOLE_AUTOSCAN_LOG': str(self.log)}
        p = mock.patch.dict(os.environ, env)
        p.start()
        self.addCleanup(p.stop)
        self.sched = autoscan.parse_schedule('weekly')

    def _argv0(self, path):
        return mock.patch.object(autoscan.sys, 'argv', [str(path)])

    def test_pins_link_not_cellar(self):
        with self._argv0(self.link):
            self.assertEqual(autoscan.resolve_program(), [str(self.link)])

    def test_relative_argv0_made_absolute(self):
        cwd = os.getcwd()
        os.chdir(self.prefix)
        self.addCleanup(os.chdir, cwd)
        with self._argv0(Path('bin') / 'vole'):
            self.assertEqual(autoscan.resolve_program(), [str(self.link)])

    def test_which_fallback_keeps_link(self):
        with self._argv0('/x/vole/__main__.py'), \
                mock.patch.object(autoscan.shutil, 'which', return_value=str(self.link)):
            self.assertEqual(autoscan.resolve_program(), [str(self.link)])

    def _write(self, program, **changes):
        pl = autoscan.build_plist(program, self.data, self.sched, self.log,
                                  path='/usr/bin:/bin')
        for key, value in changes.items():
            if value is None:
                pl.pop(key, None)
            else:
                pl[key] = value
        with open(self.plist, 'wb') as f:
            plistlib.dump(pl, f)

    def _drift(self):
        with self._argv0(self.link):
            return autoscan.plist_drift(self.plist, self.data, self.sched)

    def test_current_plist_is_quiet(self):
        self._write([str(self.link)])
        self.assertEqual(self._drift(), [])

    def test_other_path_value_is_quiet(self):
        self._write([str(self.link)], EnvironmentVariables={
            'PATH': '/somewhere/else:/usr/bin', 'HOME': str(Path.home())})
        self.assertEqual(self._drift(), [])

    def test_cellar_path_warns(self):
        self._write([str(self.cellar_bin)])
        problems = self._drift()
        self.assertEqual(len(problems), 1, problems)
        self.assertIn('Cellar', problems[0])
        self.assertIn(f'this vole is {self.link}', problems[0])

    def test_cleaned_up_cellar_warns_missing(self):
        gone = self.prefix / 'Cellar' / 'vole' / '0.9' / 'bin' / 'vole'
        self._write([str(gone)])
        self.assertEqual(self._drift(), [f'pinned vole binary missing: {gone}'])

    def test_pre_041_plist_warns_no_path(self):
        self._write([str(self.link)], EnvironmentVariables=None)
        problems = self._drift()
        self.assertIn('no PATH pinned (written before 0.4.1)', problems)

    def test_schedule_change_warns(self):
        self._write([str(self.link)], StartCalendarInterval={'Day': 1, 'Hour': 9, 'Minute': 0})
        self.assertEqual(self._drift(), ['settings differ: StartCalendarInterval'])

    def test_status_lines(self):
        state = autoscan.default_state(self.data)
        state.update({'enabled': True, 'program': [str(self.cellar_bin)]})
        autoscan.save_state(state, self.data)
        self._write([str(self.cellar_bin)], EnvironmentVariables=None)
        with self._argv0(self.link):
            lines = autoscan.status_lines(self.data)
        self.assertIn('warning: LaunchAgent is out of date — run `vole autoscan on`', lines)
        self.assertTrue(any('Cellar' in ln for ln in lines))
        self.assertTrue(any('no PATH pinned' in ln for ln in lines))
        # Read-only: the plist is untouched.
        with open(self.plist, 'rb') as f:
            self.assertNotIn('EnvironmentVariables', plistlib.load(f))

    def test_status_quiet_after_on(self):
        with self._argv0(self.link), \
                mock.patch.dict(os.environ, {'VOLE_AUTOSCAN_SKIP_LAUNCHCTL': '1'}):
            autoscan.enable(self.data)
            lines = autoscan.status_lines(self.data)
        self.assertFalse(any(ln.startswith('warning') for ln in lines), lines)

    def test_off_ignores_leftover_plist(self):
        self._write([str(self.cellar_bin)])
        with self._argv0(self.link):
            lines = autoscan.status_lines(self.data)
        self.assertFalse(any(ln.startswith('warning') for ln in lines), lines)


if __name__ == '__main__':
    unittest.main()
