# Goal-await AI 安装与使用指南

[English](AI_GUIDE.md) | **简体中文**

本文供 AI 安装、升级或使用 Goal-await 时参考。用户主动提供本文，不自动授权安装、提交远程作业或扩大业务权限。先读当前请求和 [README](../README.zh-CN.md)，保留对话中已经给出的授权。

当前版本为 `0.5.0-preview`。默认路径使用 Codex 原生 Goal 和宿主等待，并已完成普通 `/goal` 的真实运行验收。安装或讨论 Skill 不会自动开始 Goal；运行时读取安装位置中的 `SKILL.md`。

## 判断授权与范围

- 用户只询问能力时，解释默认路径和限制。只有用户要求安装，才进入安装流程。
- 用户要求安装时，从上下文确定项目级或用户级范围。范围明确就先执行只读 `plan`，核对后再安装。
- 项目级需要准确的目标路径。无法从上下文确定时，询问缺失信息。
- 用户要求推进目标时，保留已有授权和已完成的工作。安装范围不扩大文件、账号、远端作业、付费资源或发布权限。
- 用户明确要求旧 Stop/heartbeat 行为时，才讨论 `--legacy-stop`。

## 用户级安装

多个项目共用一份 Skill 时，先在仓库目录预览：

```powershell
python tools/install_user.py plan
```

读取 `plan` 的 JSON，核对用户 Skill 目录、Codex home、安装记录和将写入的文件后，再安装：

```powershell
python tools/install_user.py install
```

需要检查状态时运行：

```powershell
python tools/install_user.py inspect
```

默认写入 `~/.agents/skills/goal-await/` 与 `$CODEX_HOME/goal-await/install.json`。

默认模式不写 `hooks.json`，不创建 Stop/automation，也不要求 hook 信任。安装后新建对话或正常重新加载，使 Skill 可被发现。确需移除安装时，再单独运行 `python tools/install_user.py uninstall`。

## 项目级安装

在仓库目录预览项目级安装：

```powershell
python install.py plan --project PATH
```

将 `PATH` 换为准确的项目目录；核对 `plan` 后再安装：

```powershell
python install.py install --project PATH
```

状态可用 `python install.py inspect --project PATH` 检查，确需卸载时再单独运行 `python install.py uninstall --project PATH`。项目级默认写入项目 Skill 和 `.goal-await/install.json`，不修改 hook、用户配置或定时任务。详细说明见[项目安装指南](PROJECT_INSTALL.zh-CN.md)。

## 使用

安装并加载后，在原生 Goal 中提交普通业务请求。例如：

```text
/goal 沿用上次训练的数据划分和超参数，用新采样种子 43 重训模型。把权重和训练回执写到独立目录，并比较它与种子 42 的最佳验证误差。
```

Codex 可能根据请求内容自动选择 Goal-await。若没有选择，可以在同一 Goal 请求中加入 `$goal-await`。请求应包含业务目标、输入、预期产物和验收条件。

AI 应沿用当前原生 Goal，保留原作业 ID 或句柄，并按预计剩余时间把当前命令、会话句柄或状态查询交给宿主等待，直到终态或出现需要处理的新结果。完成前核对退出状态、实际产物和验收条件；查询工具失败与作业失败要分开处理。没有可用的宿主等待能力时，说明限制并保留已提交作业的 ID 或回执。

## 现有安装与迁移

已有 Goal-await、Goal-lite、固定 Stop 或旧 heartbeat 时，先完成或暂停旧作业并停止相关定时任务，使用当时创建安装的版本和对应安装器卸载，再按预览、安装流程安装当前版本。旧记录可以留作核对，不能继续作为活动状态。

`--legacy-stop` 只用于用户明确要求的历史兼容路径。该模式继续使用固定 Stop、heartbeat、hook 信任和旧本地状态规则。AI 使用前应在 `plan` 中核对准确的 hook、状态目录和备份位置。

## 诊断

Skill 没有被选择时，先检查安装范围是否与当前项目一致、Skill 是否已经加载，以及用户是否在原生 Goal 中提交了明确请求。不要通过第二份安装或另一条 hook 修补加载问题。

原生 Goal 入口或宿主等待不可用时，默认路径无法完成长作业跟进。报告缺少的宿主能力和当前作业状态。临时句柄失效时，根据作业 ID 和原提交回执重新查询，不要重放可能产生重复副作用的命令。

## 验收与边界

现行默认方案已通过一次普通 `/goal` 集群训练验收。早期 CPU 盲验记录了模型主动查进度和短窗口反复续等两种情况。三轮的用时、模型唤回和交付状态见 [README 的验证表](../README.zh-CN.md#验证范围)。

跨重启和休眠场景仍待验证。历史 Stop 和 heartbeat 的结果见[中文版本记录](../CHANGELOG.zh-CN.md#050-preview---2026-11-26)。
