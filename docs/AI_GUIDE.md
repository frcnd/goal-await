# Installing and using Goal-await with Codex

**English** | [简体中文](AI_GUIDE.zh-CN.md)

Use this guide with the user's request and the [README](../README.md). Confirm the requested scope from the conversation. Installation, submitting a job, allocating resources and publishing results each require the corresponding authorization.

## Setup

Use the [project installer](PROJECT_INSTALL.md) for one workspace or the [user installer](../README.md#all-projects-for-one-user) for a shared Skill. Run `plan` in that scope. Check the paths, previous record and existing Skill. If there is an older installation, follow the [migration steps](PROJECT_INSTALL.md#legacy-installations).

For the default `host-wait` mode, run `install` followed by `inspect`. Verify ownership and tell the user how to reload the Skill. A new chat can issue an ordinary `/goal` request. If selection fails, check the loaded Skill path and scope. The user can explicitly name `$goal-await`.

## Following a job

Use the installed `SKILL.md` and the active native Goal. Keep the original job ID, result location and acceptance criteria in the chat. Resolve an uncertain submission before retrying it.

Wait on the process handle or run read-only checks in the host. Choose a status interval appropriate to the job. Where supported, let the outer wait last until the next expected decision point, returning earlier on completion or failure. Repeated short outer waits can still use model calls.

If a tool loses its connection, recover the existing job by ID and verify the scheduler's terminal record. Distinguish a failed check from a failed job. If tracking must pause, retain enough information to continue. Cancelling the underlying work needs separate authorization.

Check the exit status and requested outputs before completing the native Goal. When reporting problems, distinguish the job, the Goal and the final chat response. See the [trial results](../README.md#what-we-tested) for examples.
