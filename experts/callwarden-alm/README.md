# Call Warden ALM 治理交付团

把一条 callwarden 需求从澄清推到关单：需求拆解 → 冻结实现 → 独立评审 → 验收取证 → 裁决关单，全程可追溯。

## 类型

六个可独立加载的角色，配套共享派工规程。支持单角色会话和多个 agent 之间的联动交付。

## 功能

本团把 CallWarden 已有的四角色治理（Planner、Executor、Reviewer、Adjudicator）与需求、审查和验收技能连成一条交付链。有独立范围的咨询、审查和验收也可以单角色执行。

| 阶段 | 成员 | 做什么 | 门禁 |
|---|---|---|---|
| 开工 | 钟守一（主理人） | 按用户目标选择入口、核派工资格和依赖 | 治理写入须有 canonical 绑定与相应权限 |
| 计划 | 蓝图远 | 澄清、锚定、冻结合同与 AC、按依赖分批建单 | 单个目标、负责人和写入文件，G6 建单契约 |
| 执行 | 郑兑现 | 认领当前步骤、冻结范围内实现和验证 | 同一范围单写入方，保留上报回执 |
| 评审 | 柯明察 | 独立核验、分级 findings、按授权提交 verdict | 固定版本，结论与 daemon 判定一致 |
| 验收 | 纪有据 | 按冻结的 AC 选集、执行并生成八段证据 | 独立环境，绑定评审版本，六条件判据 |
| 裁决 | 裴定论 | 核验并执行当前获准的关单或退回动作 | 核 lease、证据和实际状态迁移 |
| 收口 | 钟守一 | 汇编 REQ → 卡片 → task_id → AC → evidence | 逐项核对回执与断点 |

## 从任意 agent 会话启动角色

角色包是本目录。使用仓库源码时，将 `experts/callwarden-alm/` 作为角色包根，由各会话按角色读取 `agents/callwarden-alm-<role>.md` 与 [派工与交接规程](docs/dispatch-protocol.md)。角色 ID 后缀为 `team-lead`、`planner`、`executor`、`reviewer`、`tester`、`adjudicator`。遵循当前宿主的文件读取和角色选择方式。

可以把以下请求交给任意能读取角色文件的 agent 会话。

```text
角色 Reviewer
角色包根 <cw-alm>/experts/callwarden-alm/
先读取 agents/callwarden-alm-reviewer.md 与 docs/dispatch-protocol.md
目标仓库 <项目根>
固定代码版本 <commit>
请求 只读核查指定差异，给出覆盖矩阵、分级发现和未验证路径
```

联动交付由一个主理人统一核依赖、范围和回执。各角色可在不同 agent、宿主或窗口运行。每次派工与对应回执使用同一 `dispatch_id`，换阶段时新建派工 ID，并沿用同一任务绑定及已确认的版本交接原件。治理动作使用各自会话的身份和 lease。

## 依赖与能力

方法技能为 `requirements-cw`、`code-review-cw`、`test-cw`。可使用宿主已安装的技能，也可读取本仓 `skills/<pkg>/SKILL.md` 和其引用。共享门禁从本仓 `kernel/cw-gates.md` 或安装后注入的 `references/cw-gates.md` 读取。

`cw-planner-architect`、`cw-executor-senior-engineer`、`cw-task-loop` 及其角色协议位于上游 CallWarden 仓的 `.agents/skills/`。需要治理动作时核绑定、权限、客户端工具和 daemon 能力。

## 边界（不承诺的事）

- 角色定义提供协作规范。各会话按共享门禁注册本人 daemon 身份（`agent.register`，`agent_instance_id` 非空），再执行授权的 claim 或 lease。
- **不绕过任何门禁**。跳过 G1-G6 会让证据链失效，本团明确拒绝这类请求。
- **reviewer 与 executor 身份必须不同**（`agent_instance_id` 和 `session_id` 都要不同），否则 daemon 的角色独立性门禁会拒绝认领。

## 派工与恢复

六个角色共同使用 [派工与交接规程](docs/dispatch-protocol.md)。规程定义任务拆分、文件所有权、派工与回执、失联恢复以及评审和验收退回。多步任务一次派一个可领取的步骤。派工前核对前序证据与写入范围，恢复前核认领状态。实现缺陷沿原任务的整改步骤处理，范围和计划缺陷交 Planner。

流程图和验收场景见 [派工流程演练](docs/dispatch-flow.md)。历史试运行数据见 [短任务模式运行记录](docs/runbook-short-task-mode.md)。

## 使用示例

- 我要给 callwarden 加一个新功能：先做需求澄清和任务拆解，再实现、独立评审、验收取证，最后按 daemon 治理关单。
- 审查 CallWarden 最近的改动。用调用图选靶，输出分级报告和每条发现的整改归属。
- 对某个 AC 跑验收：选最小充分测试集，按六条件判定，补齐八段证据。

## 头像

已生成在 `avatars/` 下。替换要求：PNG/JPG，512×512 px，单张 ≤500KB。

## 宿主安装

[WorkBuddy 适配说明](docs/workbuddy-adapter.md)提供原生专家团安装、加载与派工工具的参数。Codex、Claude Code、Trae CN 及其他能读取文件的 agent 可用上方的角色入口；配套技能的宿主安装方式见仓库根 README。

## 打包分享

WorkBuddy 市场包的注册和打包见[宿主适配说明](docs/workbuddy-adapter.md)。分发给独立会话时，保留角色文件、配套规程及技能来源，记录双方所用版本。
