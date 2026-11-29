
# WorkBuddy 适配

本页记录这个宿主的原生安装和协作工具。六个角色、任务拆分和权威回执按[派工与交接规程](dispatch-protocol.md)执行。

## 安装与核对

从 cw-alm 仓库根运行已有挂载工具。它同步市场目录与 `.codebuddy-plugin/plugin.json` 声明版本对应的缓存，`settings.json` 指向主理人。选择专家包和当前版本时核对实际装载的包根。

```bash
python tools/mount.py --apply --host expert
python tools/mount.py --check --host expert
```

- 市场目录位于当前用户的 `~/.workbuddy/plugins/marketplaces/my-experts/plugins/callwarden-alm/`。
- 实际加载副本位于 `~/.workbuddy/plugins/cache/my-experts/callwarden-alm/<version>/`。
- 还需要挂载配套技能时，可运行 `python tools/mount.py --apply --host skills`。角色定义也可以引用可读的技能源码。
- 市场首次登记与分享包分别使用专家管理器的 `python scripts/register_expert.py <expert-dir>` 和 `python scripts/package_expert.py <expert-dir>`。已有登记的更新先核比对，再开新会话。

## 工具映射

- 宿主提供团队工具且请求需要联动时，主理人可通过 `TeamCreate` 建团队。单角色按授权直接进入对应工作范围。
- 使用 `Agent` 调度时，`subagent_type` 取 manifest 里的稳定角色 ID。首次派发使用该 ID 作为实例名。宿主要求重派实例名唯一时，在角色 ID 后附本次派工编号或轮次，保留角色类型及回执的映射。
- 使用 `SendMessage` 给成员传派工，成员将原件与回执发给主理人。宿主没有对应工具时，按共享规程交给明确的独立会话。
- 新派工或唤醒消息开头要求成员用 `Read` 读取已核对包根中的角色文件和共享规程。带本次实际路径和版本。T6 步骤 0 的试运行曾出现启动缓存滞后，明确磁盘路径后加载了新版。
- `TaskOutput` 消失和消息失败只是恢复线索。用 daemon 回执、工作树和认领状态确认下一动作。资源受限的历史试运行曾以 `CARGO_BUILD_JOBS=2` 限制 Rust 编译并发，效果与资源压力记录见[短任务模式运行记录](runbook-short-task-mode.md)。
