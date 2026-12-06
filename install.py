"""Install Goal-await for one project.

The default host-wait install copies only the Skill metadata and performs no
hook, trust, Git, or timer changes.  ``--legacy-stop`` selects the original
self-contained installer that adds or removes the fixed Stop hook.
"""
import argparse
import json
import os
from pathlib import Path
import shlex
import shutil
import sys
import time
import uuid


ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools.install_core import (  # noqa: E402
    HOST_WAIT_SOURCE,
    HOST_WAIT_SCHEMA_VERSION,
    LEGACY_SCRIPT_SOURCE,
    LEGACY_SKILL_SOURCE,
    HostWaitPaths,
    atomic,
    change,
    digest,
    host_wait_inspect,
    host_wait_install,
    host_wait_plan,
    host_wait_uninstall,
    json_bytes,
    legacy_source_files,
    managed_path,
    read_record,
    remove_owned_tree,
    rollback,
    skill_ownership,
    write_bytes,
)


SOURCE = HOST_WAIT_SOURCE
IGNORE_LINES = ['.goal-await/', '.agents/skills/goal-await/']


def paths(project):
    project = Path(project).expanduser().resolve()
    if not project.is_dir():
        raise ValueError('Project must be an existing directory')
    skill = managed_path(project / '.agents/skills/goal-await', project, 'Skill')
    hook = managed_path(project / '.codex/hooks.json', project, 'Hook file')
    record = managed_path(project / '.goal-await/install.json', project, 'Installation record')
    gitignore = managed_path(project / '.gitignore', project, 'Git ignore file')
    return project, skill, hook, record, gitignore


def _host_paths(project):
    project = Path(project).expanduser().resolve()
    if not project.is_dir():
        raise ValueError('Project must be an existing directory')
    skill = managed_path(project / '.agents/skills/goal-await', project, 'Skill')
    record = managed_path(project / '.goal-await/install.json', project, 'Installation record')
    return HostWaitPaths(
        scope='project',
        root=project,
        record_root=project,
        skill=skill,
        data_directory=project / '.goal-await',
        record=record,
    )


def _python(value=None):
    executable = Path(value if value is not None else sys.executable).expanduser().resolve()
    if not executable.is_file():
        raise ValueError('Python executable does not exist')
    return executable


def definition(project, python, hook_shell=None):
    project, skill, _, _, _ = paths(project)
    args = [
        str(python),
        '-X',
        'utf8',
        str(skill / 'scripts/goal_await_stop.py'),
        '--bindings',
        str(project / '.goal-await/bindings'),
        '--max-continuations',
        '3',
    ]
    return command_handler(args, hook_shell)


def command_handler(args, hook_shell=None):
    """Quote one native command consistently for project and user installs."""
    args = list(map(str, args))
    if os.name == 'nt':
        hook_shell = hook_shell or 'powershell'
        if hook_shell not in ('powershell', 'cmd'):
            raise ValueError('Windows hook shell must be powershell or cmd')
        if any(any(character in argument for character in '\r\n"%!') for argument in args):
            raise ValueError(
                'Windows hook paths containing quotes, newlines, percent or exclamation marks are unsupported')
        quoted_args = args
        if hook_shell == 'powershell':
            quoted_args = [argument.replace('`', '``').replace('$', '`$') for argument in args]
        command = ' '.join('"' + argument + '"' for argument in quoted_args)
        if hook_shell == 'powershell':
            command = '& ' + command
    else:
        command = shlex.join(args)
    return {'type': 'command', 'command': command, 'timeout': 10}


def _validate_hook_config(config):
    if not isinstance(config, dict):
        raise ValueError('Existing hook file must contain a JSON object')
    hooks = config.get('hooks', {})
    if not isinstance(hooks, dict):
        raise ValueError('Existing hooks field must be an object')
    groups = hooks.get('Stop', [])
    if not isinstance(groups, list):
        raise ValueError('Existing Stop hook groups must be a list')
    for group in groups:
        if not isinstance(group, dict) or not isinstance(group.get('hooks', []), list):
            raise ValueError('Existing Stop hook groups are malformed')


def _stop_handlers(config):
    _validate_hook_config(config)
    return [handler for group in config.get('hooks', {}).get('Stop', [])
            for handler in group.get('hooks', [])]


def _legacy_plan(project, python, hook_shell=None):
    project, skill, hook, record, _ = paths(project)
    python = _python(python)
    return {
        'action': 'plan',
        'scope': 'project',
        'install_mode': 'legacy-stop',
        'legacy_stop': True,
        'skill_source': str(LEGACY_SKILL_SOURCE),
        'script_source': str(LEGACY_SCRIPT_SOURCE),
        'project': str(project),
        'skill': str(skill),
        'hook_file': str(hook),
        'handler': definition(project, python, hook_shell),
        'data_directory': str(project / '.goal-await'),
        'record': str(record),
        'modifies_user_config': False,
        'modifies_hooks': True,
        'writes_git_config': True,
        'writes_trust': False,
        'changes_timers': False,
        'side_effects': 'none',
        'trust': 'review the exact definition with /hooks, or explicitly run tools/trust.py',
        'installation_exists': record.exists(),
    }


def plan(project, python=None, hook_shell=None, legacy_stop=False):
    if legacy_stop:
        return _legacy_plan(project, python, hook_shell)
    return host_wait_plan(_host_paths(project))


def check_legacy_install(skill, record):
    """Prevent duplicate Stop hooks while an earlier installation is active."""
    if skill.exists() or skill.is_symlink():
        raise ValueError(
            'Existing goal-lite Skill found; uninstall it with the old installer before installing goal-await')
    if record.exists() and not json.loads(record.read_text(encoding='utf-8')).get('uninstalled'):
        raise ValueError(
            'Existing goal-lite installation recorded; uninstall it with the old installer before installing goal-await')


def _legacy_install(project, python, backup_root, hook_shell=None):
    source_version = (ROOT / 'VERSION').read_text(encoding='utf-8').strip()
    project, skill, hook, record, gitignore = paths(project)
    check_legacy_install(project / '.agents/skills/goal-lite', project / '.goal-lite/install.json')
    previous_record = read_record(record)
    previous_mode = None
    if previous_record:
        if (previous_record.get('install_mode') == 'host-wait'
                or previous_record.get('schema_version') == HOST_WAIT_SCHEMA_VERSION):
            previous_mode = 'host-wait'
        elif (previous_record.get('schema_version') == 1
              or 'handler' in previous_record):
            previous_mode = 'legacy-stop'
        else:
            raise ValueError('Existing installation record has an unknown mode; inspect it before migrating')
        if previous_mode == 'host-wait' and previous_record.get('uninstalled') is not True:
            raise ValueError(
                'An active host-wait installation is recorded; uninstall it without --legacy-stop first')
    if skill.exists() or (previous_record and previous_record.get('uninstalled') is not True):
        raise ValueError('Existing installation/Skill found; inspect it and uninstall before reinstalling')
    python = _python(python)
    backup_root = Path(backup_root or (Path.home() / '.codex/backups/goal-await')).expanduser().resolve()
    if backup_root.is_relative_to(project):
        raise ValueError('Keep configuration backups outside the project')

    original_hook = hook.read_bytes() if hook.exists() else None
    original_ignore = gitignore.read_bytes() if gitignore.exists() else None
    ignore = original_ignore.decode('utf-8-sig') if original_ignore is not None else ''
    config = json.loads(original_hook.decode('utf-8-sig')) if original_hook is not None else {'hooks': {}}
    _validate_hook_config(config)
    handler = definition(project, python, hook_shell)
    if handler in _stop_handlers(config):
        raise ValueError('The exact Goal-await Stop handler already exists without an owned installation')
    groups = config.setdefault('hooks', {}).setdefault('Stop', [])
    group = {'hooks': [handler]}
    groups.append(group)

    backup = backup_root / (time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:8])
    backup.mkdir(parents=True, exist_ok=False)
    for name, data in [('hooks.json', original_hook), ('gitignore', original_ignore)]:
        if data is not None:
            (backup / name).write_bytes(data)
    if record.exists():
        shutil.copyfile(record, backup / 'previous-install.json')

    before_hook = digest(hook)
    before_ignore = digest(gitignore)
    stage = project / '.goal-await' / ('stage-' + uuid.uuid4().hex)
    changes = []
    moved = False
    skill_hashes = {}
    try:
        for relative, data in sorted(legacy_source_files().items()):
            target = stage.joinpath(*relative.split('/'))
            target.parent.mkdir(parents=True, exist_ok=True)
            text = data.decode('utf-8')
            text = text.replace('{{PYTHON_JSON}}', json.dumps(python.as_posix(), ensure_ascii=False))
            text = text.replace(
                '{{ENTRY_JSON}}',
                json.dumps((skill / 'scripts/goal_entry.py').as_posix(), ensure_ascii=False),
            )
            text = text.replace('{{SCOPE_JSON}}', json.dumps('project'))
            target.write_text(text, encoding='utf-8')
        atomic(stage / 'installation.json', {
            'workspace': str(project),
            'python': str(python),
            'schema_version': 1,
        })
        skill_hashes = {
            path.relative_to(stage).as_posix(): digest(path)
            for path in stage.rglob('*') if path.is_file()
        }
        if digest(hook) != before_hook or digest(gitignore) != before_ignore or skill.exists():
            raise ValueError('Project changed during installation; not overwritten')
        skill.parent.mkdir(parents=True, exist_ok=True)
        os.replace(stage, skill)
        moved = True
        change(hook, json_bytes(config), changes)
        additions = [line for line in IGNORE_LINES if line not in ignore.splitlines()]
        if additions:
            suffix = '' if not ignore or ignore.endswith('\n') else '\n'
            change(gitignore, (ignore + suffix + '\n'.join(additions) + '\n').encode('utf-8'), changes)
        result = {
            'schema_version': 1,
            'install_mode': 'legacy-stop',
            'scope': 'project',
            'workspace': str(project),
            'backup': str(backup),
            'handler': group['hooks'][0],
            'source_version': source_version,
            'hook_existed': original_hook is not None,
            'ignore_existed': original_ignore is not None,
            'before_hook_sha256': before_hook,
            'before_ignore_sha256': before_ignore,
            'installed_hook_sha256': digest(hook),
            'installed_ignore_sha256': digest(gitignore),
            'ignore_additions': additions,
            'skill_files': skill_hashes,
            'trusted': False,
            'uninstalled': False,
        }
        if previous_mode == 'host-wait':
            result['transitioned_from'] = previous_mode
        change(record, json_bytes(result), changes)
    except Exception as exc:
        errors = rollback(changes)
        for candidate in [stage, skill] if moved else [stage]:
            try:
                if candidate.exists():
                    if candidate == skill:
                        owned = skill_ownership(skill, skill_hashes)
                        if not owned['matches']:
                            raise ValueError('Skill changed; not removed')
                    remove_owned_tree(candidate, project)
            except Exception:
                errors.append(str(candidate))
        raise RuntimeError(f'Install failed: {exc}; backup={backup}; manual recovery paths={errors}') from None
    return {
        'installed': True,
        'scope': 'project',
        'install_mode': 'legacy-stop',
        'project': str(project),
        'backup': str(backup),
        'handler': group['hooks'][0],
        'trust_required': True,
        'next_step': 'Review/trust this exact Stop definition once, then use a fresh or reloaded chat.',
    }


def install(project, python=None, backup_root=None, hook_shell=None, legacy_stop=False):
    if not legacy_stop:
        return host_wait_install(_host_paths(project))
    return _legacy_install(project, python, backup_root, hook_shell)


def _legacy_uninstall(project, timers_paused=False):
    project, skill, hook, record, gitignore = paths(project)
    meta = read_record(record)
    if meta is None:
        raise ValueError('No installation record found')
    if meta.get('install_mode') == 'host-wait' or meta.get('schema_version') == HOST_WAIT_SCHEMA_VERSION:
        raise ValueError('This is a host-wait installation; rerun uninstall without --legacy-stop')
    for path in (project / '.goal-await/runs').glob('*/state.json'):
        state = json.loads(path.read_text(encoding='utf-8'))
        if state.get('state') in ['RUNNING', 'WAITING']:
            raise ValueError('Pause or finish active goals before uninstall')
        if state.get('automation_id') and not timers_paused:
            raise ValueError(
                'Verify native timers are paused, then add --timers-paused; local state cannot confirm this')
    owned = skill_ownership(skill, meta.get('skill_files'))
    if not owned['matches']:
        raise ValueError('Installed Skill changed; preserve/review changes before uninstall')
    expected = project / '.agents/skills/goal-await'
    if skill.resolve() != expected.resolve() or not expected.resolve().is_relative_to(project) or skill.is_symlink():
        raise ValueError('Unexpected Skill deletion target')
    config = json.loads(hook.read_text(encoding='utf-8-sig'))
    _validate_hook_config(config)
    matches = [
        (group, handler)
        for group in config.get('hooks', {}).get('Stop', [])
        for handler in group.get('hooks', [])
        if handler == meta['handler']
    ]
    if len(matches) != 1:
        raise ValueError('Own hook changed or missing; inspect manually')
    group, handler = matches[0]
    group['hooks'].remove(handler)
    if not group['hooks']:
        config['hooks']['Stop'].remove(group)
    if not config['hooks']['Stop']:
        del config['hooks']['Stop']

    restore_ignore = digest(gitignore) == meta['installed_ignore_sha256']
    ignore_bytes = Path(meta['backup']) / 'gitignore'
    ignore_bytes = ignore_bytes.read_bytes() if restore_ignore and meta['ignore_existed'] else None
    stage = project / '.goal-await' / ('uninstall-' + uuid.uuid4().hex)
    os.replace(skill, stage)
    changes = []
    try:
        hook_data = None if not meta['hook_existed'] and config == {'hooks': {}} else json_bytes(config)
        change(hook, hook_data, changes)
        if restore_ignore:
            change(gitignore, ignore_bytes, changes)
        meta['uninstalled'] = True
        change(record, json_bytes(meta), changes)
    except Exception as exc:
        errors = rollback(changes)
        try:
            os.replace(stage, skill)
        except Exception:
            errors.append(str(stage))
        raise RuntimeError(f'Uninstall failed: {exc}; manual recovery paths={errors}') from None
    retained_copy = None
    try:
        remove_owned_tree(stage, project / '.goal-await')
    except Exception:
        retained_copy = str(stage)
    return {
        'uninstalled': True,
        'scope': 'project',
        'install_mode': 'legacy-stop',
        'state_retained': True,
        'retained_copy': retained_copy,
        'trust': 'An inert trust entry may remain in user config. Remove only its exact key after reviewing it; no user config was overwritten.',
    }


def uninstall(project, timers_paused=False, legacy_stop=False):
    if not legacy_stop:
        return host_wait_uninstall(_host_paths(project))
    return _legacy_uninstall(project, timers_paused)


def _legacy_inspect(project, python=None, hook_shell=None):
    result = _legacy_plan(project, python, hook_shell)
    result['action'] = 'inspect'
    _, skill, hook, record, _ = paths(project)
    meta = read_record(record)
    result.update({
        'installed': bool(meta and not meta.get('uninstalled')),
        'uninstalled': None if meta is None else bool(meta.get('uninstalled')),
        'ownership_ok': None,
        'hook_owned': None,
    })
    if meta is None:
        return result
    try:
        owned = skill_ownership(skill, meta.get('skill_files'))
        result['ownership_ok'] = owned['matches']
        differences = {key: owned[key] for key in ('missing', 'extra', 'modified') if owned[key]}
        if differences:
            result['ownership_differences'] = differences
    except Exception as exc:
        result['ownership_ok'] = False
        result['ownership_error'] = str(exc)
    try:
        config = json.loads(hook.read_text(encoding='utf-8-sig'))
        result['hook_owned'] = _stop_handlers(config).count(meta.get('handler')) == 1
    except Exception as exc:
        result['hook_owned'] = False
        result['hook_error'] = str(exc)
    return result


def inspect(project, python=None, hook_shell=None, legacy_stop=False):
    if legacy_stop:
        return _legacy_inspect(project, python, hook_shell)
    return host_wait_inspect(_host_paths(project))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['plan', 'install', 'inspect', 'uninstall'], nargs='?', default='plan')
    parser.add_argument('--project', type=Path, required=True)
    parser.add_argument('--python', type=Path, default=Path(sys.executable))
    parser.add_argument('--backup-root', type=Path)
    parser.add_argument('--hook-shell', choices=['powershell', 'cmd'],
                        help='Legacy Stop command shell (default: powershell)')
    parser.add_argument('--legacy-stop', action='store_true',
                        help='Install/remove the original fixed Stop hook and bundled scripts')
    parser.add_argument('--timers-paused', action='store_true',
                        help='Legacy uninstall: confirm native timers were checked and paused')
    args = parser.parse_args()
    try:
        if args.action == 'install':
            result = install(args.project, args.python, args.backup_root,
                             args.hook_shell, args.legacy_stop)
        elif args.action == 'uninstall':
            result = uninstall(args.project, args.timers_paused, args.legacy_stop)
        elif args.action == 'inspect':
            result = inspect(args.project, args.python, args.hook_shell, args.legacy_stop)
        else:
            result = plan(args.project, args.python, args.hook_shell, args.legacy_stop)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except Exception as exc:
        print(json.dumps({'error': type(exc).__name__ + ': ' + str(exc)}, ensure_ascii=False),
              file=sys.stderr)
        raise SystemExit(1)


if __name__ == '__main__':
    main()
