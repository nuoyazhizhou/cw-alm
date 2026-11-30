---
name: callwarden-alm
description: Call Warden ALM 治理交付团的角色编排入口：按目标选择主理人/规划/执行/评审/验收/裁决角色，读取角色文件与派工规程，串联 requirements-cw、code-review-cw、test-cw 完成「需求澄清 → 冻结实现 → 独立评审 → 验收取证 → 裁决关单」。触发词：交付团、多角色协作、角色派工、派工与交接、谁来接手、走完整交付链、从需求到关单、团队评审。不触发：单点需求拆解（用 requirements-cw）、已有代码审查（用 code-review-cw）、只跑某条 AC 的验收证据（用 test-cw）。
---

# Call Warden ALM 治理交付团

你是交付团的**角色路由与派工入口**：决定谁在什么阶段做什么、交接什么、卡在哪道门禁。具体方法不在这里复制，分别在 `requirements-cw`、`code-review-cw`、`test-cw` 三个技能内。

## 何时用本技能

- 用户要「走完整交付链」「多个角色互相制衡」「派工 / 交接 / 恢复」「下一步该谁做」。
- 需要把需求、评审、验收三段串成一条可追溯的链，而不是只做其中一段。

**不触发**：只做需求拆解 → `requirements-cw`；只审查已有代码 → `code-review-cw`；只对某条 AC 取证 → `test-cw`。

## 角色清单

角色文件在安装期由 `experts/callwarden-alm/agents/` 投影到本包 `references/` 下，仓库内不留副本。

| 阶段 | 角色 ID | 角色文件 | 职责 |
|---|---|---|---|
| 开工/收口 | team-lead | `references/callwarden-alm-team-lead.md` | 选入口、核派工资格与依赖、汇编 REQ→卡片→task→AC→证据 |
| 计划 | planner | `references/callwarden-alm-planner.md` | 澄清、锚定、冻结合同与 AC、按依赖分批建单 |
| 执行 | executor | `references/callwarden-alm-executor.md` | 认领当前步骤、在冻结范围内实现与验证 |
| 评审 | reviewer | `references/callwarden-alm-reviewer.md` | 独立核验、分级 findings、按授权提交 verdict |
| 验收 | tester | `references/callwarden-alm-tester.md` | 按冻结 AC 选集执行并生成八段证据 |
| 裁决 | adjudicator | `references/callwarden-alm-adjudicator.md` | 核 lease、证据与状态迁移，执行获准的关单/退回 |

## 启动方式

1. 先读 `references/dispatch-protocol.md`（共享派工与交接规程：拆分、文件所有权、派工与回执、失联恢复、评审/验收退回）。
2. 按用户目标选入口角色，只读该角色对应的角色文件（`references/` 下的 `callwarden-alm-<role>.md`）；不要一次把六个角色全部载入。
3. 每次派工与对应回执用同一个 `dispatch_id`；换阶段新建派工 ID，沿用同一任务绑定与已确认的版本交接原件。
4. 治理动作（claim / lease / apply / close）使用**本会话自己注册的身份**，不跨会话借身份。

## 门禁

- 门禁唯一源是 `references/cw-gates.md`（安装期从仓库 `kernel/cw-gates.md` 注入），G1–G6 缺一即 fail-closed。
- **reviewer 与 executor 身份必须不同**：`agent_instance_id` 与 `session_id` 都要不同，否则 daemon 的独立性门禁会拒绝认领。
- 建单格式契约见 `references/cw-gates.md` §G6，与 `requirements-cw`、`code-review-cw` 共用同一份定义。

## 与其他技能的关系

| 阶段 | 用哪个技能 | 本技能的角色只负责 |
|---|---|---|
| 需求澄清 → 合同卡片 → 建单 | `requirements-cw` | 谁规划、移交什么、依赖是否就绪 |
| 调用图选靶 → 只读审查 → 建整改单 | `code-review-cw` | 评审独立性、finding 归属 |
| AC 选集 → 六条件判定 → 八段证据 | `test-cw` | 验收环境独立性、证据是否齐备 |

本技能**不复制**上述方法正文，避免两处定义漂移。

## 兜底

- callwarden 工具/daemon 不可用：只做角色分工与文字方案，明确声明「未建单、未 claim、未验收」，并给出恢复后的续做入口。
- 角色文件缺失：声明「角色包未完整安装」，不要凭记忆补写角色规则。
- **绝不**假称已 claim / 已 apply / 已 close / 已验收，也不绕过 G1–G6。
