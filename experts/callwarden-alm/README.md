# Call Warden ALM 治理交付团

把一条 callwarden 需求从澄清推到关单：需求拆解 → 冻结实现 → 独立评审 → 验收取证 → 裁决关单，全程可追溯。

## 类型

六个可独立加载的角色，配套共享派工规程。支持单角色会话和多个 agent 之间的联动交付。

## 角色

本团把 CallWarden 已有四角色治理（Planner、Executor、Reviewer、Adjudicator）与需求、审查、验收技能连成交付链；独立范围的咨询、审查和验收也可单角色执行。共享流程只维护在[派工与交接规程](docs/dispatch-protocol.md)，角色文件只保留职责、独立性与动作入口。

| 阶段 | 角色 | 职责 | 关键门禁 |
|---|---|---|---|
| 开工/收口 | 钟守一（主理人） | 选入口、核派工资格与依赖、汇编 REQ → 卡片 → task_id → AC → 证据 | canonical 绑定与权限；逐项回执 |
| 计划 | 蓝图远 | 澄清、锚定、冻结合同与 AC、分批建单 | 单目标/负责人/写入文件，G6 建单契约 |
| 执行 | 郑兑现 | 认领当前步骤、冻结范围内实现与验证 | 单写入方，保留上报回执 |
| 评审 | 柯明察 | 独立核验、分级 findings、按授权提交 verdict | 固定版本，结论与 daemon 判定一致 |
| 验收 | 纪有据 | 按冻结 AC 选集执行并生成八段证据 | 独立环境，绑定版本，六条件 |
| 裁决 | 裴定论 | 核验并执行获准的关单或退回 | lease、证据与实际状态迁移 |

## 从任意 agent 会话启动角色

角色包是本目录。使用仓库源码时，以 `experts/callwarden-alm/` 为角色包根，按角色读取 `agents/callwarden-alm-<role>.md` 与 [派工与交接规程](docs/dispatch-protocol.md)；角色 ID 后缀为 `team-lead`、`planner`、`executor`、`reviewer`、`tester`、`adjudicator`。遵循当前宿主的文件读取与角色选择方式。

```text
角色 Reviewer
角色包根 <cw-alm>/experts/callwarden-alm/
先读取 agents/callwarden-alm-reviewer.md 与 docs/dispatch-protocol.md
目标仓库 <项目根>
固定代码版本 <commit>
请求 只读核查指定差异，给出覆盖矩阵、分级发现和未验证路径
```

联动交付由一个主理人统一核依赖、范围和回执；各角色可在不同 agent、宿主或窗口运行。每次派工与对应回执使用同一 `dispatch_id`，换阶段新建派工 ID，沿用同一任务绑定及已确认的版本交接原件；治理动作使用各自会话的身份与 lease。

## 依赖与能力

方法技能为 `requirements-cw`、`code-review-cw`、`test-cw`：可使用宿主已安装技能，或读取本仓 `skills/<pkg>/SKILL.md` 及其引用。共享门禁读本仓 `kernel/cw-gates.md` 或安装后注入的 `references/cw-gates.md`。

需要治理动作时核绑定、权限、客户端工具和 daemon 能力；上游 `cw-planner-architect`、`cw-executor-senior-engineer`、`cw-task-loop` 及其角色协议存在时可参考，不要求本机路径或上游源树。

## 边界（不承诺的事）

- 角色定义只提供协作规范。各会话按共享门禁注册本人 daemon 身份（`agent.register`，`agent_instance_id` 非空），再执行获授权的 claim 或 lease。
- **不绕过任何门禁**。跳过 G1–G6 会使证据链失效，本团明确拒绝这类请求。
- **reviewer 与 executor 身份必须不同**（`agent_instance_id` 与 `session_id` 均须不同），否则 daemon 的独立性门禁拒绝认领。

## 派工与恢复

六个角色共用 [派工与交接规程](docs/dispatch-protocol.md)：任务拆分、文件所有权、派工与回执、失联恢复、评审/验收退回与追溯。多步任务一次派一个可领取步骤；实现缺陷沿原任务整改步骤处理，计划/范围缺陷内部修订。流程图与场景见 [派工流程演练](docs/dispatch-flow.md)；历史试运行记录见 [短任务模式运行记录](docs/runbook-short-task-mode.md)。

## 使用示例

- 给 callwarden 加新功能：先澄清需求与拆解任务，再实现、独立评审、验收取证，最后按 daemon 治理关单。
- 审查 CallWarden 最近改动：用调用图选靶，输出分级报告和每条发现的整改归属。
- 对某条 AC 跑验收：选最小充分测试集，按六条件判定，补齐八段证据。

## 头像

已生成在 `avatars/` 下。替换要求：PNG/JPG，512×512 px，单张 ≤500KB。

## 宿主安装

[WorkBuddy 适配说明](docs/workbuddy-adapter.md)提供原生专家团安装、加载与派工工具的参数。Codex、Claude Code、Trae CN 及其他能读取文件的 agent 可用上方角色入口；配套技能的宿主安装方式见仓库根 README。

## 打包分享

WorkBuddy 市场包的注册与打包见[宿主适配说明](docs/workbuddy-adapter.md)。分发给独立会话时，保留角色文件、配套规程及技能来源，并记录双方所用版本。
