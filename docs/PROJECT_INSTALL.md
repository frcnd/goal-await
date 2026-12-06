# Install Goal-await in one project

**English** | [简体中文](PROJECT_INSTALL.zh-CN.md)

Use this scope to make the Skill available in a particular project. For a shared installation, follow the [user instructions](../README.md#all-projects-for-one-user). If you already have Goal-await or Goal-lite, read [Legacy installations](#legacy-installations) first.

## Install and check

Use Python 3.11+ and keep the source directory available for upgrades or removal. Run the following from the directory containing `install.py`. Replace `PATH` with your existing project directory, quoting it if it contains spaces.

```powershell
python install.py plan --project PATH
```

Review the target and mode. The default `host-wait` mode installs `SKILL.md` and `agents/openai.yaml` under `.agents/skills/goal-await/` in the project. It stores the installation record and file hashes in `.goal-await/install.json`. It leaves hook, trust and Git settings alone. Keep local installation records out of commits.

```powershell
python install.py install --project PATH
python install.py inspect --project PATH
```

Check `installed: true`, `ownership_ok: true` and `hook_required: false`. Open a new chat or reload the Skill. Start a native `/goal` with a task and its acceptance criteria.

## Remove the default installation

```powershell
python install.py uninstall --project PATH
```

If the installer reports changed files or a mismatch, preserve the edits and inspect the installation before trying again. A running external job has its own lifecycle. Keep its ID and results location if you need to resume tracking.

## Legacy installations

Finish or pause existing goals and check that their native timers have stopped. Uninstall using the version and scope that created the installation. If that installer requires `--timers-paused`, confirm the timer state first. Retain old records and backups for reference. Install the new Skill after the old Stop installation has been removed.

For explicit compatibility use only, add `--legacy-stop` to the current installer for every operation, starting with `python install.py plan --project PATH --legacy-stop`. This selects the old local state, fixed Stop hook and heartbeat workflow. Review the exact hook before granting trust. Availability of scheduled operations depends on the host. To remove this mode, use `python install.py uninstall --project PATH --legacy-stop` with the appropriate timer confirmation.

See the [AI guide](AI_GUIDE.md) and [version history](../CHANGELOG.md).
