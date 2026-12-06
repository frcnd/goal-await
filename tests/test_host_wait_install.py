"""Offline lifecycle checks for the default hook-free host-wait install."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


REPO = Path(__file__).resolve().parents[1]
PROJECT_INSTALLER = REPO / 'install.py'
USER_INSTALLER = REPO / 'tools/install_user.py'


class HostWaitInstall(unittest.TestCase):
    def setUp(self):
        work = REPO / '.test-work'
        work.mkdir(exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(dir=work)
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name).resolve()
        self.project = self.base / 'project with spaces'
        self.project.mkdir()
        self.home = self.base / 'home with spaces'
        self.home.mkdir()
        self.codex = self.home / '.codex'
        self.env = dict(os.environ, PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1')

    def run_cli(self, script, *args, cwd=None, ok=True):
        result = subprocess.run(
            [sys.executable, '-B', '-X', 'utf8', str(script), *map(str, args)],
            cwd=cwd or self.base,
            env=self.env,
            capture_output=True,
            text=True,
            encoding='utf-8',
            timeout=20,
        )
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        payload = next(line for line in reversed(result.stderr.splitlines())
                       if line.lstrip().startswith('{'))
        return json.loads(payload)

    def project_cli(self, action, *args, ok=True):
        return self.run_cli(PROJECT_INSTALLER, action, '--project', self.project,
                            '--python', sys.executable, *args, cwd=self.project, ok=ok)

    def user_cli(self, action, *args, ok=True):
        return self.run_cli(USER_INSTALLER, action, '--home', self.home,
                            '--codex-home', self.codex, '--python', sys.executable,
                            *args, ok=ok)

    @staticmethod
    def snapshot(root):
        if not root.exists():
            return {}
        return {
            path.relative_to(root).as_posix(): (None if path.is_dir() else path.read_bytes())
            for path in root.rglob('*')
        }

    def test_project_lifecycle_install_only_skill_metadata(self):
        hooks = self.project / '.codex/hooks.json'
        hooks.parent.mkdir()
        hooks.write_text('{"hooks":{"Stop":[{"hooks":[{"type":"command","command":"echo keep"}]}]}}',
                         encoding='utf-8')
        gitignore = self.project / '.gitignore'
        gitignore.write_text('keep-this-rule/\n', encoding='utf-8')
        state = self.project / '.goal-await/runs/old/state.json'
        state.parent.mkdir(parents=True)
        state.write_text('{"state":"DONE"}\n', encoding='utf-8')
        project_before = self.snapshot(self.project)

        plan = self.project_cli('plan')
        self.assertEqual(self.snapshot(self.project), project_before)
        self.assertEqual(plan['install_mode'], 'host-wait')
        self.assertEqual(plan['files'], ['SKILL.md', 'agents/openai.yaml'])
        self.assertIsNone(plan['handler'])
        self.assertFalse(plan['modifies_hooks'])
        self.assertFalse(plan['writes_git_config'])
        self.assertFalse(plan['writes_trust'])
        self.assertFalse(plan['changes_timers'])

        installed = self.project_cli('install')
        self.assertTrue(installed['installed'])
        self.assertEqual(installed['install_mode'], 'host-wait')
        self.assertIn('/goal', installed['next_step'])
        self.assertNotIn('$goal-await', installed['next_step'])
        skill = self.project / '.agents/skills/goal-await'
        self.assertEqual(
            {name for name, data in self.snapshot(skill).items() if data is not None},
            {'SKILL.md', 'agents/openai.yaml'},
        )
        self.assertEqual(hooks.read_bytes(), project_before['.codex/hooks.json'])
        self.assertEqual(gitignore.read_bytes(), project_before['.gitignore'])
        self.assertEqual(state.read_bytes(), project_before['.goal-await/runs/old/state.json'])
        record = json.loads((self.project / '.goal-await/install.json').read_text(encoding='utf-8'))
        self.assertEqual(record['install_mode'], 'host-wait')
        self.assertEqual(record['scope'], 'project')

        inspected = self.project_cli('inspect')
        self.assertTrue(inspected['installed'])
        self.assertTrue(inspected['ownership_ok'])
        self.assertFalse(inspected['hook_required'])
        self.assertIn('existing host-wait installation',
                      self.project_cli('install', ok=False)['error'])

        removed = self.project_cli('uninstall')
        self.assertTrue(removed['uninstalled'])
        self.assertFalse(skill.exists())
        self.assertEqual(hooks.read_bytes(), project_before['.codex/hooks.json'])
        self.assertEqual(gitignore.read_bytes(), project_before['.gitignore'])
        self.assertEqual(state.read_bytes(), project_before['.goal-await/runs/old/state.json'])
        final_record = json.loads((self.project / '.goal-await/install.json').read_text(encoding='utf-8'))
        self.assertTrue(final_record['uninstalled'])

    def test_fresh_project_install_creates_no_hook_or_git_config(self):
        self.project_cli('install')
        self.assertFalse((self.project / '.codex').exists())
        self.assertFalse((self.project / '.gitignore').exists())
        skill = self.project / '.agents/skills/goal-await'
        self.assertFalse((skill / 'scripts').exists())
        self.assertFalse((skill / 'installation.json').exists())

    def test_user_lifecycle_is_hook_free(self):
        skill = self.home / '.agents/skills/goal-await'
        state = self.codex / 'goal-await/runs/retained/state.json'
        state.parent.mkdir(parents=True)
        state.write_text('{"state":"DONE"}\n', encoding='utf-8')
        hooks = self.codex / 'hooks.json'
        hooks.write_bytes(b'not-json-and-not-read-by-host-wait')
        home_before = self.snapshot(self.home)

        plan = self.user_cli('plan')
        self.assertEqual(self.snapshot(self.home), home_before)
        self.assertEqual(plan['install_mode'], 'host-wait')
        self.assertIsNone(plan['hook_file'])

        installed = self.user_cli('install')
        self.assertTrue(installed['installed'])
        self.assertEqual(
            {name for name, data in self.snapshot(skill).items() if data is not None},
            {'SKILL.md', 'agents/openai.yaml'},
        )
        self.assertEqual(hooks.read_bytes(), home_before['.codex/hooks.json'])
        self.assertFalse((self.codex / 'config.toml').exists())
        self.assertTrue(state.exists())
        inspected = self.user_cli('inspect')
        self.assertTrue(inspected['installed'])
        self.assertTrue(inspected['ownership_ok'])

        removed = self.user_cli('uninstall')
        self.assertTrue(removed['uninstalled'])
        self.assertFalse(skill.exists())
        self.assertEqual(hooks.read_bytes(), home_before['.codex/hooks.json'])
        self.assertTrue(state.exists())

    def test_edited_skill_is_preserved_and_uninstall_refuses(self):
        self.project_cli('install')
        skill = self.project / '.agents/skills/goal-await'
        target = skill / 'SKILL.md'
        edited = target.read_bytes() + b'\nuser edit\n'
        target.write_bytes(edited)
        before_record = (self.project / '.goal-await/install.json').read_bytes()

        refused = self.project_cli('uninstall', ok=False)
        self.assertIn('changed', refused['error'])
        self.assertEqual(target.read_bytes(), edited)
        self.assertEqual((self.project / '.goal-await/install.json').read_bytes(), before_record)
        inspected = self.project_cli('inspect')
        self.assertFalse(inspected['ownership_ok'])
        self.assertIn('modified', inspected['ownership_differences'])

    def test_added_empty_directory_is_treated_as_user_editing(self):
        self.project_cli('install')
        skill = self.project / '.agents/skills/goal-await'
        added = skill / 'user-notes'
        added.mkdir()
        refused = self.project_cli('uninstall', ok=False)
        self.assertIn('changed', refused['error'])
        self.assertTrue(added.is_dir())
        inspected = self.project_cli('inspect')
        self.assertFalse(inspected['ownership_ok'])
        self.assertIn('user-notes', inspected['ownership_differences']['extra'])

    def test_existing_unmanaged_skill_is_not_overwritten(self):
        skill = self.project / '.agents/skills/goal-await'
        skill.mkdir(parents=True)
        existing = skill / 'SKILL.md'
        existing.write_text('user-owned Skill\n', encoding='utf-8')
        before = self.snapshot(skill)
        refused = self.project_cli('install', ok=False)
        self.assertIn('Existing Skill', refused['error'])
        self.assertEqual(self.snapshot(skill), before)
        self.assertFalse((self.project / '.goal-await/install.json').exists())

    def test_record_write_failure_rolls_back_skill(self):
        spec = importlib.util.spec_from_file_location('host_wait_project_installer', PROJECT_INSTALLER)
        installer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(installer)
        with patch('tools.install_core.change', side_effect=OSError('simulated record lock')):
            with self.assertRaises(RuntimeError):
                installer.install(self.project, legacy_stop=False)
        self.assertFalse((self.project / '.agents/skills/goal-await').exists())
        self.assertFalse((self.project / '.goal-await/install.json').exists())

    def test_uninstall_record_failure_restores_skill(self):
        self.project_cli('install')
        skill = self.project / '.agents/skills/goal-await'
        record = self.project / '.goal-await/install.json'
        record_before = record.read_bytes()
        spec = importlib.util.spec_from_file_location('host_wait_uninstall_installer', PROJECT_INSTALLER)
        installer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(installer)
        with patch('tools.install_core.change', side_effect=OSError('simulated record lock')):
            with self.assertRaises(RuntimeError):
                installer.uninstall(self.project, legacy_stop=False)
        self.assertTrue(skill.exists())
        self.assertEqual(record.read_bytes(), record_before)

    def test_legacy_install_requires_the_explicit_mode(self):
        self.project_cli('install', '--legacy-stop', '--backup-root', self.base / 'backups',
                         '--hook-shell', 'cmd')
        skill = self.project / '.agents/skills/goal-await'
        hook = self.project / '.codex/hooks.json'
        before_hook = hook.read_bytes()
        before_skill = self.snapshot(skill)
        refused = self.project_cli('install', ok=False)
        self.assertIn('active legacy Stop', refused['error'])
        self.assertEqual(hook.read_bytes(), before_hook)
        self.assertEqual(self.snapshot(skill), before_skill)

    def test_project_clean_legacy_uninstall_allows_host_wait_transition(self):
        backup_root = self.base / 'project-transition-backups'
        installed = self.project_cli(
            'install', '--legacy-stop', '--backup-root', backup_root, '--hook-shell', 'cmd')
        legacy_backup = Path(installed['backup'])
        self.assertTrue(legacy_backup.is_dir())
        self.project_cli('uninstall', '--legacy-stop')
        legacy_backup_snapshot = self.snapshot(legacy_backup)
        tombstone_path = self.project / '.goal-await/install.json'
        tombstone_bytes = tombstone_path.read_bytes()
        tombstone = json.loads(tombstone_bytes)
        self.assertTrue(tombstone['uninstalled'])
        self.assertTrue(legacy_backup.is_dir())

        plan = self.project_cli('plan')
        self.assertEqual(plan['record_mode'], 'legacy-stop')
        self.assertFalse(plan['installation_exists'])
        migrated = self.project_cli('install')
        self.assertTrue(migrated['installed'])
        record = json.loads(tombstone_path.read_text(encoding='utf-8'))
        self.assertEqual(record['install_mode'], 'host-wait')
        self.assertEqual(record['transition']['from_install_mode'], 'legacy-stop')
        self.assertEqual(record['transition']['previous_record'], tombstone)
        self.assertEqual(record['transition']['previous_record_sha256'],
                         hashlib.sha256(tombstone_bytes).hexdigest())
        self.assertTrue(legacy_backup.is_dir())
        self.assertEqual(self.snapshot(legacy_backup), legacy_backup_snapshot)

        inspected = self.project_cli('inspect')
        self.assertTrue(inspected['installed'])
        self.assertTrue(inspected['ownership_ok'])
        self.assertFalse(inspected['hook_required'])
        self.project_cli('uninstall')
        retained = json.loads(tombstone_path.read_text(encoding='utf-8'))
        self.assertTrue(retained['uninstalled'])
        self.assertEqual(retained['transition']['previous_record'], tombstone)

    def test_project_clean_host_wait_uninstall_allows_explicit_legacy_transition(self):
        self.project_cli('install')
        refused = self.project_cli(
            'install', '--legacy-stop', '--backup-root', self.base / 'refused-backups', ok=False)
        self.assertIn('active host-wait', refused['error'])
        self.project_cli('uninstall')
        record_path = self.project / '.goal-await/install.json'
        host_tombstone = record_path.read_bytes()
        backup_root = self.base / 'project-reverse-transition-backups'
        installed = self.project_cli(
            'install', '--legacy-stop', '--backup-root', backup_root, '--hook-shell', 'cmd')
        self.assertEqual(installed['install_mode'], 'legacy-stop')
        self.assertEqual((Path(installed['backup']) / 'previous-install.json').read_bytes(),
                         host_tombstone)
        record = json.loads(record_path.read_text(encoding='utf-8'))
        self.assertEqual(record['transitioned_from'], 'host-wait')
        inspected = self.project_cli('inspect', '--legacy-stop')
        self.assertTrue(inspected['ownership_ok'])
        self.assertTrue(inspected['hook_owned'])
        self.project_cli('uninstall', '--legacy-stop')
        retained = json.loads(record_path.read_text(encoding='utf-8'))
        self.assertTrue(retained['uninstalled'])
        self.assertTrue(Path(installed['backup']).is_dir())

    def test_user_clean_legacy_uninstall_allows_host_wait_transition(self):
        installed = self.user_cli('install', '--legacy-stop', '--hook-shell', 'cmd')
        legacy_backup = Path(installed['backup'])
        self.user_cli('uninstall', '--legacy-stop')
        legacy_backup_snapshot = self.snapshot(legacy_backup)
        record_path = self.codex / 'goal-await/install.json'
        tombstone_bytes = record_path.read_bytes()
        tombstone = json.loads(tombstone_bytes)
        self.assertTrue(tombstone['uninstalled'])
        self.assertTrue(legacy_backup.is_dir())
        self.assertEqual(self.snapshot(legacy_backup), legacy_backup_snapshot)

        migrated = self.user_cli('install')
        self.assertTrue(migrated['installed'])
        record = json.loads(record_path.read_text(encoding='utf-8'))
        self.assertEqual(record['transition']['previous_record'], tombstone)
        self.assertEqual(record['transition']['previous_record_sha256'],
                         hashlib.sha256(tombstone_bytes).hexdigest())
        inspected = self.user_cli('inspect')
        self.assertTrue(inspected['installed'])
        self.assertTrue(inspected['ownership_ok'])
        self.user_cli('uninstall')
        retained = json.loads(record_path.read_text(encoding='utf-8'))
        self.assertTrue(retained['uninstalled'])
        self.assertTrue(legacy_backup.is_dir())

    def test_user_clean_host_wait_uninstall_allows_explicit_legacy_transition(self):
        self.user_cli('install')
        refused = self.user_cli('install', '--legacy-stop', ok=False)
        self.assertIn('active host-wait', refused['error'])
        self.user_cli('uninstall')
        record_path = self.codex / 'goal-await/install.json'
        host_tombstone = record_path.read_bytes()
        installed = self.user_cli('install', '--legacy-stop', '--hook-shell', 'cmd')
        self.assertEqual((Path(installed['backup']) / 'previous-install.json').read_bytes(),
                         host_tombstone)
        record = json.loads(record_path.read_text(encoding='utf-8'))
        self.assertEqual(record['transitioned_from'], 'host-wait')
        inspected = self.user_cli('inspect', '--legacy-stop')
        self.assertTrue(inspected['ownership_ok'])
        self.assertTrue(inspected['hook_owned'])
        self.user_cli('uninstall', '--legacy-stop')
        self.assertTrue(Path(installed['backup']).is_dir())


if __name__ == '__main__':
    unittest.main()
