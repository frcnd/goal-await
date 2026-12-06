"""Shared installation primitives and the hook-free host-wait lifecycle."""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import uuid


REPO = Path(__file__).resolve().parents[1]
HOST_WAIT_SOURCE = REPO / 'skill/goal-await'
LEGACY_SKILL_SOURCE = REPO / 'skill/legacy-stop'
LEGACY_SCRIPT_SOURCE = REPO / 'skill/goal-await/scripts'
HOST_WAIT_FILES = ('SKILL.md', 'agents/openai.yaml')
HOST_WAIT_SCHEMA_VERSION = 2
LEGACY_SCHEMA_VERSION = 1


@dataclass(frozen=True)
class HostWaitPaths:
    """Validated locations managed by one host-wait installation."""
    scope: str
    root: Path
    record_root: Path
    skill: Path
    data_directory: Path
    record: Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def atomic(path, value):
    write_bytes(path, json_bytes(value))


def write_bytes(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if value is None:
        path.unlink(missing_ok=True)
        return
    temporary = path.with_name('.' + path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        temporary.write_bytes(value)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def change(path, data, changes):
    path = Path(path)
    before = path.read_bytes() if path.exists() else None
    write_bytes(path, data)
    changes.append((path, before, digest(path)))


def rollback(changes):
    errors = []
    for path, before, after in reversed(changes):
        try:
            if digest(path) != after:
                raise ValueError('File changed concurrently; not overwritten')
            write_bytes(path, before)
        except Exception:
            errors.append(str(path))
    return errors


def remove_owned_tree(path, parent):
    resolved = Path(path).resolve()
    parent = Path(parent).resolve()
    if resolved == parent or not resolved.is_relative_to(parent) or is_link(path):
        raise ValueError('Unexpected recursive deletion target')
    shutil.rmtree(resolved)


def is_link(path):
    path = Path(path)
    return path.is_symlink() or bool(getattr(path, 'is_junction', lambda: False)())


def managed_path(raw, root, label):
    """Resolve a target while rejecting links and escapes below root."""
    raw = Path(raw)
    root = Path(root).resolve()
    try:
        relative = raw.relative_to(root)
    except ValueError:
        raise ValueError(f'{label} must stay inside its allowed directory') from None
    current = root
    for part in relative.parts:
        current /= part
        if is_link(current):
            raise ValueError(f'{label} must not contain a symbolic link or junction')
    resolved = raw.resolve()
    if resolved != raw or not resolved.is_relative_to(root):
        raise ValueError(f'{label} resolves outside its allowed directory')
    return resolved


def _source_file(source_root, relative):
    relative_path = PurePosixPath(relative)
    if relative_path.is_absolute() or '..' in relative_path.parts:
        raise ValueError('Source relative paths must stay inside the Skill source')
    source = source_root.joinpath(*relative_path.parts)
    source = managed_path(source, source_root, f'Source file {relative}')
    if not source.is_file():
        raise ValueError(f'Source file is missing: {relative}')
    return source.read_bytes()


def host_wait_source_files():
    if not HOST_WAIT_SOURCE.is_dir():
        raise ValueError(f'Host-wait Skill source is missing: {HOST_WAIT_SOURCE}')
    return {name: _source_file(HOST_WAIT_SOURCE, name) for name in HOST_WAIT_FILES}


def legacy_source_files():
    """Return the saved legacy Skill plus the scripts it embeds."""
    if not LEGACY_SKILL_SOURCE.is_dir():
        raise ValueError(f'Legacy Skill source is missing: {LEGACY_SKILL_SOURCE}')
    if not LEGACY_SCRIPT_SOURCE.is_dir():
        raise ValueError(f'Legacy scripts are missing: {LEGACY_SCRIPT_SOURCE}')
    files = {name: _source_file(LEGACY_SKILL_SOURCE, name) for name in HOST_WAIT_FILES}
    for current, directories, filenames in os.walk(LEGACY_SCRIPT_SOURCE, followlinks=False):
        current_path = Path(current)
        for directory in list(directories):
            candidate = current_path / directory
            if is_link(candidate):
                raise ValueError(f'Legacy scripts contain a symbolic link: {candidate}')
            if directory == '__pycache__':
                directories.remove(directory)
        for filename in sorted(filenames):
            source = current_path / filename
            if source.suffix == '.pyc':
                continue
            relative = source.relative_to(LEGACY_SCRIPT_SOURCE).as_posix()
            files['scripts/' + relative] = _source_file(LEGACY_SCRIPT_SOURCE, relative)
    return files


def _skill_files(root):
    root = Path(root)
    if is_link(root) or not root.is_dir():
        raise ValueError('Installed Skill directory is missing or unsafe')
    result = {}
    for current, directories, filenames in os.walk(root, followlinks=False):
        current_path = Path(current)
        for directory in list(directories):
            candidate = current_path / directory
            if is_link(candidate):
                raise ValueError('Installed Skill contains a symbolic link')
            if directory == '__pycache__':
                directories.remove(directory)
        for filename in filenames:
            path = current_path / filename
            if is_link(path):
                raise ValueError('Installed Skill contains a symbolic link')
            if path.suffix == '.pyc':
                continue
            result[path.relative_to(root).as_posix()] = digest(path)
    return result


def _skill_directories(root):
    root = Path(root)
    if is_link(root) or not root.is_dir():
        raise ValueError('Installed Skill directory is missing or unsafe')
    result = set()
    for current, directories, _ in os.walk(root, followlinks=False):
        current_path = Path(current)
        for directory in list(directories):
            candidate = current_path / directory
            if is_link(candidate):
                raise ValueError('Installed Skill contains a symbolic link')
            if directory == '__pycache__':
                directories.remove(directory)
                continue
            result.add(candidate.relative_to(root).as_posix())
    return result


def skill_ownership(root, expected):
    if not isinstance(expected, dict):
        raise ValueError('Installation record has no valid Skill file hashes')
    safe_expected = {}
    for name, value in expected.items():
        relative = PurePosixPath(name)
        if relative.is_absolute() or '..' in relative.parts or not value:
            raise ValueError('Installation record contains an unsafe Skill file path')
        safe_expected[relative.as_posix()] = value
    expected_directories = set()
    for name in safe_expected:
        parent = PurePosixPath(name).parent
        while str(parent) not in ('', '.'):
            expected_directories.add(parent.as_posix())
            parent = parent.parent
    actual = _skill_files(root)
    actual_directories = _skill_directories(root)
    extra_files = set(actual) - set(safe_expected)
    extra_directories = actual_directories - expected_directories
    return {
        'matches': actual == safe_expected and actual_directories == expected_directories,
        'missing': sorted(set(safe_expected) - set(actual)),
        'extra': sorted(extra_files | extra_directories),
        'extra_directories': sorted(extra_directories),
        'missing_directories': sorted(expected_directories - actual_directories),
        'modified': sorted(name for name in set(actual) & set(safe_expected)
                           if actual[name] != safe_expected[name]),
        'files': actual,
    }


def read_record(path):
    path = Path(path)
    if not path.exists():
        return None
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f'Existing installation record is invalid: {exc}') from None
    if not isinstance(value, dict):
        raise ValueError('Existing installation record must be an object')
    return value


def _record_mode(record):
    if (record.get('schema_version') == HOST_WAIT_SCHEMA_VERSION
            and record.get('install_mode') == 'host-wait'):
        return 'host-wait'
    if record.get('schema_version') == LEGACY_SCHEMA_VERSION or 'handler' in record:
        return 'legacy-stop'
    return 'unknown'


def _checked_paths(paths):
    if paths.scope not in ('project', 'user'):
        raise ValueError('Unknown installation scope')
    root = Path(paths.root).resolve()
    record_root = Path(paths.record_root).resolve()
    skill = managed_path(paths.skill, root, 'Skill')
    data = managed_path(paths.data_directory, record_root, 'Data directory')
    record = managed_path(paths.record, record_root, 'Installation record')
    return HostWaitPaths(paths.scope, root, record_root, skill, data, record)


def _version():
    path = REPO / 'VERSION'
    try:
        value = path.read_text(encoding='utf-8').strip()
    except OSError as exc:
        raise ValueError(f'Version file is unreadable: {exc}') from None
    if not value:
        raise ValueError('Version file is empty')
    return value


def host_wait_plan(paths):
    paths = _checked_paths(paths)
    host_wait_source_files()
    record = read_record(paths.record)
    record_mode = _record_mode(record) if record is not None else None
    return {
        'action': 'plan',
        'scope': paths.scope,
        'install_mode': 'host-wait',
        'legacy_stop': False,
        'skill_source': str(HOST_WAIT_SOURCE),
        'skill': str(paths.skill),
        'data_directory': str(paths.data_directory),
        'record': str(paths.record),
        'files': list(HOST_WAIT_FILES),
        'skill_exists': paths.skill.exists() or is_link(paths.skill),
        'installation_exists': bool(record and record.get('uninstalled') is not True),
        'record_mode': record_mode,
        'source_version': _version(),
        'side_effects': 'none',
        'modifies_hooks': False,
        'modifies_user_config': False,
        'writes_git_config': False,
        'writes_trust': False,
        'changes_timers': False,
        'hook_required': False,
        'hook_file': None,
        'handler': None,
        'trust_required': False,
        'trust': 'No hook or trust change is required. Reload the Skill after installation.',
    }


def _assert_current(path, expected, label):
    if digest(path) != expected:
        raise ValueError(f'{label} changed during installation; not overwritten')


def _safe_cleanup(path, parent, errors):
    try:
        if path.exists() or is_link(path):
            remove_owned_tree(path, parent)
    except Exception:
        errors.append(str(path))


def host_wait_install(paths):
    paths = _checked_paths(paths)
    files = host_wait_source_files()
    previous = read_record(paths.record)
    previous_mode = None
    if previous is not None:
        previous_mode = _record_mode(previous)
        if previous_mode not in ('host-wait', 'legacy-stop'):
            raise ValueError('Existing installation record has an unknown mode; inspect it before migrating')
        if previous.get('uninstalled') is not True:
            if previous_mode == 'legacy-stop':
                raise ValueError(
                    'An active legacy Stop installation is recorded; uninstall it with --legacy-stop first')
            raise ValueError('An existing host-wait installation is recorded; inspect or uninstall it first')
    if paths.skill.exists() or is_link(paths.skill):
        raise ValueError('Existing Skill found at the managed path; inspect and preserve it before installing')

    skill_parent = managed_path(paths.skill.parent, paths.root, 'Skill parent')
    skill_parent.mkdir(parents=True, exist_ok=True)
    if paths.skill.exists() or is_link(paths.skill):
        raise ValueError('A same-named Skill appeared during installation')

    stage = skill_parent / ('.goal-await-stage-' + uuid.uuid4().hex)
    if is_link(stage) or stage.exists():
        raise ValueError('Skill staging path already exists')
    before_record = digest(paths.record)
    changes = []
    moved = False
    try:
        stage.mkdir(parents=False, exist_ok=False)
        for relative, data in files.items():
            target = stage.joinpath(*PurePosixPath(relative).parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        installed_hashes = _skill_files(stage)
        _assert_current(paths.record, before_record, 'Installation record')
        if paths.skill.exists() or is_link(paths.skill):
            raise ValueError('A same-named Skill appeared during installation')
        os.replace(stage, paths.skill)
        moved = True
        record = {
            'schema_version': HOST_WAIT_SCHEMA_VERSION,
            'install_mode': 'host-wait',
            'scope': paths.scope,
            'skill': str(paths.skill),
            'data_directory': str(paths.data_directory),
            'skill_files': installed_hashes,
            'source_version': _version(),
            'uninstalled': False,
        }
        if previous is not None and previous_mode != 'host-wait':
            record['transition'] = {
                'from_install_mode': previous_mode,
                'previous_record_sha256': before_record,
                'previous_record': previous,
            }
        change(paths.record, json_bytes(record), changes)
    except Exception as exc:
        errors = rollback(changes)
        if moved:
            try:
                owned = skill_ownership(paths.skill, installed_hashes)
                if not owned['matches']:
                    raise ValueError('Installed Skill changed; not removed')
                remove_owned_tree(paths.skill, skill_parent)
            except Exception:
                errors.append(str(paths.skill))
        _safe_cleanup(stage, skill_parent, errors)
        raise RuntimeError(
            f'Host-wait installation failed: {exc}; manual recovery paths={errors}') from None
    return {
        'installed': True,
        'scope': paths.scope,
        'install_mode': 'host-wait',
        'skill': str(paths.skill),
        'data_directory': str(paths.data_directory),
        'record': str(paths.record),
        'files': list(files),
        'source_version': record['source_version'],
        'hook_required': False,
        'trust_required': False,
        'next_step': 'Reload this Skill in Codex, then start with an ordinary /goal request.',
    }


def host_wait_inspect(paths):
    paths = _checked_paths(paths)
    record = read_record(paths.record)
    skill_exists = paths.skill.exists() or is_link(paths.skill)
    result = {
        'action': 'inspect',
        'scope': paths.scope,
        'install_mode': 'host-wait',
        'legacy_stop': False,
        'skill_source': str(HOST_WAIT_SOURCE),
        'skill': str(paths.skill),
        'data_directory': str(paths.data_directory),
        'record': str(paths.record),
        'files': list(HOST_WAIT_FILES),
        'skill_exists': skill_exists,
        'installed': False,
        'uninstalled': None,
        'ownership_ok': None,
        'hook_required': False,
        'hook_file': None,
        'handler': None,
    }
    if record is None:
        if skill_exists:
            result['ownership_ok'] = False
            result['ownership_error'] = 'Skill exists without a managed installation record'
        return result

    mode = _record_mode(record)
    result['record_mode'] = mode
    result['installed'] = record.get('uninstalled') is not True
    result['uninstalled'] = record.get('uninstalled') is True
    result['schema_version'] = record.get('schema_version')
    if mode != 'host-wait':
        result['incompatible'] = True
        result['install_mode'] = mode
        result['legacy_stop_required'] = mode == 'legacy-stop'
        return result

    result['source_version'] = record.get('source_version')
    try:
        if Path(record.get('skill', '')).resolve() != paths.skill:
            raise ValueError('Recorded Skill path does not match the managed path')
        if Path(record.get('data_directory', '')).resolve() != paths.data_directory:
            raise ValueError('Recorded data directory does not match the managed path')
        if record.get('uninstalled') is not True and skill_exists:
            owned = skill_ownership(paths.skill, record.get('skill_files'))
            result['ownership_ok'] = owned['matches']
            differences = {key: owned[key] for key in ('missing', 'extra', 'modified') if owned[key]}
            if differences:
                result['ownership_differences'] = differences
        elif record.get('uninstalled') is True:
            result['ownership_ok'] = None
        else:
            result['ownership_ok'] = False
            result['ownership_error'] = 'Installed Skill directory is missing'
    except Exception as exc:
        result['ownership_ok'] = False
        result['ownership_error'] = str(exc)
    return result


def host_wait_uninstall(paths):
    paths = _checked_paths(paths)
    meta = read_record(paths.record)
    if meta is None:
        raise ValueError('No installation record found')
    mode = _record_mode(meta)
    if mode == 'legacy-stop':
        raise ValueError('This is a legacy Stop installation; rerun uninstall with --legacy-stop')
    if mode != 'host-wait':
        raise ValueError('Installation record does not belong to this installer')
    if meta.get('uninstalled') is True:
        return {
            'uninstalled': True,
            'already_uninstalled': True,
            'scope': paths.scope,
            'install_mode': 'host-wait',
            'state_retained': True,
            'record': str(paths.record),
        }
    if meta.get('scope') != paths.scope:
        raise ValueError('Installation record belongs to another installation scope')
    if Path(meta.get('skill', '')).resolve() != paths.skill:
        raise ValueError('Installation record Skill path does not match the managed path')
    if Path(meta.get('data_directory', '')).resolve() != paths.data_directory:
        raise ValueError('Installation record data directory does not match the managed path')

    owned = skill_ownership(paths.skill, meta.get('skill_files'))
    if not owned['matches']:
        raise ValueError('Installed Skill changed; preserve and review the edits before uninstalling')
    skill_parent = managed_path(paths.skill.parent, paths.root, 'Skill parent')
    stage = skill_parent / ('.goal-await-uninstall-' + uuid.uuid4().hex)
    if stage.exists() or is_link(stage):
        raise ValueError('Uninstall staging path already exists')
    before_record = digest(paths.record)
    os.replace(paths.skill, stage)

    changes = []
    try:
        _assert_current(paths.record, before_record, 'Installation record')
        meta['uninstalled'] = True
        change(paths.record, json_bytes(meta), changes)
    except Exception as exc:
        errors = rollback(changes)
        try:
            os.replace(stage, paths.skill)
        except Exception:
            errors.append(str(stage))
        raise RuntimeError(
            f'Host-wait uninstall failed: {exc}; manual recovery paths={errors}') from None

    retained_copy = None
    try:
        remove_owned_tree(stage, skill_parent)
    except Exception:
        retained_copy = str(stage)
    return {
        'uninstalled': True,
        'scope': paths.scope,
        'install_mode': 'host-wait',
        'state_retained': True,
        'record': str(paths.record),
        'retained_copy': retained_copy,
        'hook_removed': False,
        'trust_unchanged': True,
        'timers_unchanged': True,
    }
