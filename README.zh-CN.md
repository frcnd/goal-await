# Goal-await

[English](README.md) | **简体中文**

Goal-await 是面向 Codex 原生 Goal 的长作业 Skill，用于训练、仿真、构建、批处理或数据报告等需要持续运行的任务。当前版本为 `0.5.0-preview`，默认路径已完成普通 `/goal` 的真实运行验收。

默认路径使用 **Codex 原生 Goal + 宿主等待**。Goal-await 不维护另一套目标状态机，不登记 heartbeat，不要求 Stop hook、hook 信任或 automation。

## 使用

安装并让 Codex 加载 Skill 后，在原生 Goal 中提交普通业务请求。例如，已有一次基准训练时，可以这样提交重训任务。

```text
/goal 沿用上次训练的数据划分和超参数，用新采样种子 43 重训模型。把权重和训练回执写到独立目录，并比较它与种子 42 的最佳验证误差。
```

Codex 可能根据请求内容自动选择 Goal-await。若当前对话没有选择它，可以在同一 Goal 请求中加入 `$goal-await`。请求应说明业务目标、输入、预期产物和验收条件；已有上下文中的信息不用重复。

作业运行较久时，Goal-await 会保留原作业 ID 或句柄，在该原生 Goal 中利用宿主等待当前命令、会话句柄或状态查询；有终态或需要处理的新结果时再回到聊天验收。完成条件由用户要求的产物和验收结果决定。

## 安装

安装需要 Python 3.11+ 和可加载 Skill 的 Codex 环境。默认安装不写 Stop hook，不要求 hook 信任，也不创建 automation。

### 用户级安装

多个项目共用一份 Skill 时，先在仓库目录预览：

```powershell
python tools/install_user.py plan
```

核对返回 JSON 中的目标用户目录、Codex home、安装记录和将写入的文件后，再安装：

```powershell
python tools/install_user.py install
```

需要检查状态时运行：

```powershell
python tools/install_user.py inspect
```

默认写入：

| 位置 | 内容 |
|---|---|
| `~/.agents/skills/goal-await/` | 当前用户共用的 Skill 元数据 |
| `$CODEX_HOME/goal-await/install.json` | 安装记录与文件摘要 |

`CODEX_HOME` 未设置时通常为 `~/.codex`。安装完成后新建对话或正常重新加载，使 Skill 可被发现。确需移除安装时，再单独运行 `python tools/install_user.py uninstall`；它只处理归属明确的安装文件，并保留其他 Skill、hook 和业务产物。

### 项目级安装

只在一个项目中启用时，先预览：

```powershell
python install.py plan --project PATH
```

将 `PATH` 换为准确的项目目录；核对计划后再安装：

```powershell
python install.py install --project PATH
```

项目状态可运行 `python install.py inspect --project PATH` 检查。需要卸载时，在确认要移除安装后单独运行 `python install.py uninstall --project PATH`。项目级细节、旧安装迁移和显式 `--legacy-stop` 路径见[项目安装指南](docs/PROJECT_INSTALL.zh-CN.md)。AI 代用户安装或操作时，见[AI 安装与使用指南](docs/AI_GUIDE.zh-CN.md)。

## 从旧版升级

已有 Goal-await、Goal-lite、固定 Stop 或旧 heartbeat 安装时，先完成或暂停旧作业并停止相关定时任务，再使用当时创建该安装的版本卸载，最后按上面的预览、安装流程安装当前版本。旧记录可以留作核对；不要在旧 Stop 仍启用时叠加默认安装，也不要手工删除来源不明的 hook 或 Skill。

`--legacy-stop` 只用于明确要求旧固定 Stop/heartbeat 行为的场景。该模式继续需要 Stop hook、准确信任、automation 和旧本地状态规则。

## 验证范围

| 运行 | 结果与证据边界 |
|---|---|
| 2026-11-26 CPU 评估 | 50 条轨迹、300 次重启和 1,050 个窗口均完成。作业约 160 秒，其中最后 27.4 秒在宿主调用中等待。聊天中途两次清点预测文件。 |
| 2026-11-26 三种子补算 | 150 条轨迹在 416.7 秒后完成。聊天没有查询业务进度，但对同一宿主调用发起五次 60 秒等待，五次均有模型计量。提交前遇到的 HTTP 429 经恢复后继续，完成后的 429 使聊天未能发出最终答复。 |
| 2026-11-27 单卡训练 | 作业运行 1 小时 33 分 32 秒。聊天选用 97 分 30 秒的外层窗口，宿主每 50 秒查询状态，期间模型唤回 0 次。终态后约 40 秒返回，聊天在同一 turn 核对退出码、指标和产物哈希，完成原生 Goal 并交付结果。 |

三轮均使用普通 `/goal` 请求。各版等待策略的变化见[中文版本记录](CHANGELOG.zh-CN.md#050-preview---2026-11-26)。

当前未承诺跨重启恢复、休眠期间继续、全天无人值守或其他平台兼容。

## 反馈与贡献

问题反馈和开发检查见[CONTRIBUTING.zh-CN.md](CONTRIBUTING.zh-CN.md)。请只提供必要的脱敏信息，并注明使用的是默认原生 Goal 路径还是显式 `--legacy-stop` 路径。本项目采用 [MIT 许可证](LICENSE)，允许使用、修改、商用和再分发，须保留版权及许可声明。
