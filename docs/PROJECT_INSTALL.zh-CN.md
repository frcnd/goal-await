# Goal-await 项目级安装

[English](PROJECT_INSTALL.md) | **简体中文**

项目级安装只在指定项目中启用 Goal-await。默认模式使用 Codex 原生 Goal 和宿主等待，安装器写入 Skill 元数据和安装记录，不登记固定 Stop hook、heartbeat 或 automation。

多个项目共用一份 Skill 时，按 [README 的用户级安装说明](../README.zh-CN.md#用户级安装) 操作。AI 代用户操作时另读 [AI 安装与使用指南](AI_GUIDE.zh-CN.md)。

## 前置条件

- 使用包含当前安装器、`VERSION` 和 `skill/goal-await/` 的源码目录。
- 使用 Python 3.11+。安装器只依赖 Python 标准库。
- 准备一个已存在、路径准确且可写的目标项目目录。
- 使用支持原生 Goal 的 Codex 环境。默认运行时还需要宿主能保持当前 turn，等待命令、会话句柄或其他可中断的等待窗口。
- 当前版本为 `0.5.0-preview`，默认路径已完成普通 `/goal` 的真实运行验收。

## 预览、安装、检查

在 Goal-await 源码目录预览；将 `python` 换成实际 Python 可执行文件，将 `PATH` 换为准确的项目路径：

```powershell
python install.py plan --project PATH
```

`plan` 是只读预览，显示安装模式、目标路径、Skill 来源、安装记录以及将写入的文件。核对 JSON 后再安装：

```powershell
python install.py install --project PATH
```

`install` 在默认模式下不写 `.codex/hooks.json`，不创建 Stop/automation，也不要求 hook 信任。安装完成后新建对话或正常重新加载当前对话，让 Skill 被发现。

需要检查状态时运行：

```powershell
python install.py inspect --project PATH
```

`inspect` 读取安装记录并检查本安装的文件归属。返回路径与状态以实际 JSON 为准。

## 写入位置

默认安装包括：

| 位置 | 内容 |
|---|---|
| `.agents/skills/goal-await/` | 本项目的 Skill 元数据 |
| `.goal-await/install.json` | 安装记录与文件摘要 |

具体路径和差异以 `plan` 返回为准。默认安装不修改 hook、用户配置或定时任务，因此不产生这些配置备份。安装器不写登录文件、模型、provider 或业务产物，也不改变 Codex 程序。

默认安装不需要信任任何 hook。若计划中出现待信任的 Stop，先确认安装模式是否就是用户要求的 `--legacy-stop`。

## 现有安装与升级

目标项目已有 Goal-await、Goal-lite、固定 Stop 或旧 heartbeat 时，先完成或暂停旧目标、保留必要产物，并停止相关定时任务。使用当时创建该安装的版本和对应安装器卸载，不要先删除 Skill 或手改 hook 来绕过归属检查。确认旧安装已移除后，再执行当前版本的 `plan` 和 `install`，重新加载后用普通 `/goal` 请求开始。

旧目标记录和配置备份可以留作核对，但不能继续作为活动状态参与新安装。旧版卸载若要求额外确认，以当时安装器的文档和输出为准。

## 显式旧版模式

`--legacy-stop` 用于用户明确要求保留旧固定 Stop/heartbeat 路径的场景。先预览：

```powershell
python install.py plan --project PATH --legacy-stop
```

核对旧 hook、状态目录和备份位置后，再安装：

```powershell
python install.py install --project PATH --legacy-stop
```

该模式会恢复旧版的 Stop hook、heartbeat/automation、hook 信任要求、本地目标状态和相应备份。它不是默认模式，也不由“继续执行”“等待结果”等普通措辞自动选择。

旧版计划中的 Stop 必须逐字核对后再信任。只在用户明确选择该兼容路径时使用，不要与默认模式同时安装。检查旧版状态可在同一命令后加上 `--legacy-stop`；卸载时也须保留这个标志。

## 卸载

默认安装可直接使用：

```powershell
python install.py uninstall --project PATH
```

卸载只处理归属明确且未被修改的安装文件，保留业务产物和其他 Skill/hook。若记录显示仍在运行或等待，或属于旧 Stop 路径，先处理作业和原生定时任务，再按安装器要求卸载。

若卸载显式旧版模式，使用对应命令：

```powershell
python install.py uninstall --project PATH --legacy-stop
```

文件被修改、所有权记录不匹配或发现并发变化时，安装器会停止。保留现场，依据备份和记录核对后处理，不要用整份旧备份覆盖较新的项目配置。

## 相关文档

- [README](../README.zh-CN.md)
- [AI 安装与使用指南](AI_GUIDE.zh-CN.md)
- [中文版本记录](../CHANGELOG.zh-CN.md#050-preview---2026-11-26)
