# Goal-await

**English** | [简体中文](README.zh-CN.md)

Goal-await helps Codex follow long jobs to completion in the current chat. In **0.5.0-preview**, native Goal manages the objective and continuation. The Skill asks the host to wait on the running command or check the job ID until there is a result to act on. The chat then verifies the exit status and deliverables.

## Use it

Open a fresh chat in your project after installation. Give `/goal` the task, inputs, resource limits and acceptance criteria. For example, if you already have a baseline run, try this request.

```text
/goal Retrain the model with sampling seed 43. Keep the previous data split and hyperparameters. Save the weights and run record in a new directory and compare the best validation error with seed 42.
```

Codex can select the Skill from the task description. You can also mention `$goal-await` explicitly.

The interval between status checks can be much shorter than the time the model spends waiting. For example, the host can check a cluster job every minute while the chat holds a single interruptible wait for the expected training time. Each time the model has to renew that outer wait, it uses another model call.

## Install

Use Python 3.11 or later and a Codex environment with native Goal and support for waiting on running commands. The installers use the Python standard library. Choose one scope and run the commands from the extracted source directory. If you have an older installation, follow [Upgrading](#upgrading) first.

### One project

Replace `PATH` with the project directory. Review the plan before installing.

```powershell
python install.py plan --project PATH
```

```powershell
python install.py install --project PATH
python install.py inspect --project PATH
```

For removal, run `python install.py uninstall --project PATH`. See the [project guide](docs/PROJECT_INSTALL.md) for paths and ownership checks.

### All projects for one user

Check the target home directories in the plan.

```powershell
python tools/install_user.py plan
```

```powershell
python tools/install_user.py install
python tools/install_user.py inspect
```

The Skill lives in `~/.agents/skills/goal-await/`. The installer records file hashes in `$CODEX_HOME/goal-await/install.json`. The default Codex home is `~/.codex`. To remove this installation, run `python tools/install_user.py uninstall`.

For either scope, check that `installed` and `ownership_ok` are true and `install_mode` is `host-wait`. Reload the Skill or open a new chat. The default installation requires no Stop hook, hook trust or scheduled automation. See the [AI guide](docs/AI_GUIDE.md) if Codex is helping with setup.

## Upgrading

Finish or pause old goals and verify that their timers have stopped. Use the original installer and scope to uninstall the old version, then install this version. Keep the old records for reference. Start a native Goal when you want to continue the work, including the original job ID if it is still running.

The explicit `--legacy-stop` option retains the earlier fixed Stop workflow for compatibility. See the [migration notes](docs/PROJECT_INSTALL.md#legacy-installations).

## What we tested

Three ordinary `/goal` requests in isolated Windows desktop worktrees informed the waiting instructions.

| Trial | Observed behavior |
|---|---|
| CPU evaluation, November 26, 2026 | The job finished in about 160 seconds. The chat counted output files twice while doing other work and blocked for the last 27.4 seconds. |
| Three-seed replay, November 26 | Five 60-second waits on the same host operation each used a model call. An HTTP 429 before submission required a follow-up. Another 429 interrupted the final reply after the report was saved. |
| Single-GPU training, November 27 | Training took 1 h 33 min 32 s. The host checked status every 50 seconds. A single wait with a 97 min 30 s window returned about 40 seconds after job completion, with zero intervening model calls. The chat verified the exit code, metrics and hashes and completed the Goal in the same turn. |

Recovery across restarts, machine sleep and behavior on other platforms remain unverified. See the [changelog](CHANGELOG.md) and [contribution guide](CONTRIBUTING.md). Distributed under the [MIT License](LICENSE).
