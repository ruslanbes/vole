"""`vole uninstall`: per-source commands, refusals, and end-to-end runs with fake tools.

The CLI tests put small shell scripts named like the real tools (brew, asdf, …) in a temp dir
and run vole with PATH limited to it, so no test can uninstall real software.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from vole import inventory, paths, sources, undo
from tests.test_scan import ROOT

FAKE_TOOL = '''#!/bin/sh
printf '%s\\n' "${0##*/} $*" >> "$FAKE_LOG"
case "$FAKE_MODE" in
  fail) exit 3 ;;
  prompt) read answer || exit 9 ;;
esac
exit 0
'''


class CommandTests(unittest.TestCase):
    def test_commands_per_source(self):
        expected = {
            'brew-formula': [['brew', 'uninstall', '--formula', 'jq']],
            'brew-cask': [['brew', 'uninstall', '--cask', 'jq']],
            'cargo': [['cargo', 'uninstall', 'jq']],
            'pipx': [['pipx', 'uninstall', 'jq']],
            'uv-tool': [['uv', 'tool', 'uninstall', 'jq']],
            'npm-global': [['npm', 'uninstall', '--global', 'jq']],
            'yarn-global': [['yarn', 'global', 'remove', 'jq', '--non-interactive']],
            'pnpm-global': [['pnpm', 'remove', '--global', 'jq']],
            'mise': [['mise', 'uninstall', '--all', '--yes', 'jq']],
            'asdf': [['asdf', 'uninstall', 'jq', '1.0'], ['asdf', 'uninstall', 'jq', '2.0']],
            'ollama': [['ollama', 'rm', 'jq']],
        }
        self.assertEqual(set(sources.UNINSTALLERS), set(expected))
        for source, cmds in expected.items():
            self.assertEqual(sources.UNINSTALLERS[source]('jq', ['1.0', '2.0']), cmds, source)

    def test_every_source_is_covered_once(self):
        both = set(sources.UNINSTALLERS) & set(sources.MANUAL_HINTS)
        self.assertEqual(both, set())
        self.assertEqual(set(sources.MANUAL_HINTS),
                         {'app', 'app-store', 'steam', 'go-install', 'local-bin'})

    def test_managers_point_at_known_sources(self):
        known = set(sources.UNINSTALLERS) | set(sources.MANUAL_HINTS)
        for name, source in sources.MANAGERS.items():
            self.assertEqual(name, name.lower())
            self.assertIn(source, known, name)


class CliTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.data = root / 'data'
        self.data.mkdir()
        self.bin = root / 'bin'
        self.bin.mkdir()
        self.log = root / 'tool.log'
        for tool in ('brew', 'asdf'):
            self._fake(tool)
        self._inventory(
            software={'jq': self._entry('json'), 'black': self._entry('fmt'),
                      'pipx': self._entry('python apps'), 'DaisyDisk': self._entry('disk'),
                      'nodejs': self._entry('runtime')},
            dropped={},
            versions={'jq': ('brew-formula', ['1.8.1']), 'black': ('pipx', ['24.1']),
                      'pipx': ('brew-formula', ['1.7']), 'DaisyDisk': ('app-store', ['4.3']),
                      'nodejs': ('asdf', ['20.1.0', '22.3.0']),
                      'orphan': ('brew-cask', ['1.0'])})

    @staticmethod
    def _entry(why):
        return {'why': why, 'added': '2026-01-01', 'status': 'active'}

    def _fake(self, tool):
        path = self.bin / tool
        path.write_text(FAKE_TOOL)
        path.chmod(0o755)

    def _inventory(self, software, dropped, versions):
        inventory.save(paths.software_path(self.data), software)
        inventory.save(paths.dropped_path(self.data), dropped)
        inventory.save(paths.versions_path(self.data),
                       {k: {'source': s, 'versions': v} for k, (s, v) in versions.items()})

    def _snapshot(self):
        return {p.name: p.read_bytes() for p in sorted(self.data.glob('*.json'))}

    def _run(self, *args, answer=None, mode=''):
        env = {'PATH': str(self.bin), 'HOME': os.environ.get('HOME', ''),
               'VOLE_DATA_DIR': str(self.data), 'FAKE_LOG': str(self.log), 'FAKE_MODE': mode}
        return subprocess.run(
            [sys.executable, '-m', 'vole', 'uninstall', *args], cwd=str(ROOT), env=env,
            input=answer, capture_output=True, text=True, timeout=30)

    def _calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def _archived(self, name):
        return inventory.load(paths.dropped_path(self.data)).get(name)

    def test_confirm_runs_tool_and_archives(self):
        r = self._run('jq', answer='yes\n')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('brew uninstall --formula jq', r.stdout)
        self.assertEqual(self._calls(), ['brew uninstall --formula jq'])
        self.assertNotIn('jq', inventory.load(paths.software_path(self.data)))
        entry = self._archived('jq')
        self.assertEqual((entry['archived_by'], entry['source'], entry['why']),
                         ('user', 'brew-formula', 'json'))
        self.assertEqual(undo.depth(self.data), 1)

    def test_case_insensitive_name(self):
        r = self._run('JQ', '--force')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self._calls(), ['brew uninstall --formula jq'])

    def test_answer_no_changes_nothing(self):
        before = self._snapshot()
        r = self._run('jq', answer='no\n')
        self.assertEqual(r.returncode, 1)
        self.assertIn('cancelled', r.stderr)
        self.assertEqual(self._calls(), [])
        self.assertEqual(self._snapshot(), before)

    def test_force_skips_prompt(self):
        r = self._run('jq', '--force')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn('confirm', r.stdout)
        self.assertEqual(self._calls(), ['brew uninstall --formula jq'])

    def test_failure_leaves_inventory_unchanged(self):
        before = self._snapshot()
        r = self._run('jq', '--force', mode='fail')
        self.assertEqual(r.returncode, 1)
        self.assertIn('`brew uninstall --formula jq` exited 3; inventory unchanged', r.stderr)
        self.assertEqual(self._snapshot(), before)

    def test_tool_that_prompts_fails_instead_of_hanging(self):
        before = self._snapshot()
        r = self._run('jq', '--force', mode='prompt')
        self.assertEqual(r.returncode, 1)
        self.assertIn('exited 9', r.stderr)
        self.assertEqual(self._snapshot(), before)

    def test_every_version_for_asdf(self):
        r = self._run('nodejs', '--force')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self._calls(), ['asdf uninstall nodejs 20.1.0',
                                         'asdf uninstall nodejs 22.3.0'])

    def test_tool_missing(self):
        (self.bin / 'brew').unlink()
        r = self._run('jq', '--force')
        self.assertEqual(r.returncode, 1)
        self.assertIn('brew not found on PATH', r.stderr)

    def test_refusals_run_nothing(self):
        before = self._snapshot()
        cases = (
            (('j*',), 'one name at a time'),
            (('nothing',), "source of 'nothing' unknown"),
            (('DaisyDisk',), 'Error: uninstalling DaisyDisk not supported\n'
                             'To uninstall: move "DaisyDisk.app" from Applications to the Trash\n'),
            (('pipx',), 'pipx still manages 1 package(s) — uninstall them first (`vole list pipx`)'),
        )
        for args, message in cases:
            r = self._run(*args, '--force')
            self.assertEqual(r.returncode, 1, args)
            self.assertIn(message, r.stderr, args)
        self.assertEqual(self._calls(), [])
        self.assertEqual(self._snapshot(), before)

    def test_manager_without_packages_is_allowed(self):
        self._inventory(software={'pipx': self._entry('python apps')}, dropped={},
                        versions={'pipx': ('brew-formula', ['1.7'])})
        r = self._run('pipx', '--force')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self._calls(), ['brew uninstall --formula pipx'])

    def test_already_dropped_entry_stays_archived(self):
        self._inventory(
            software={},
            dropped={'jq': dict(self._entry('json'), status='dropped', archived_by='user',
                                source='brew-formula')},
            versions={'jq': ('brew-formula', ['1.8.1'])})
        r = self._run('jq', '--force')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self._archived('jq')['archived_by'], 'user')

    def test_not_in_inventory(self):
        r = self._run('orphan', '--force')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('orphan uninstalled (not in software.json or dropped.json)', r.stdout)
        self.assertEqual(self._calls(), ['brew uninstall --cask orphan'])


if __name__ == '__main__':
    unittest.main()
