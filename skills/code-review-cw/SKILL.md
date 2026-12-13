---
name: code-review-cw
description: 图谱选靶与独立代码审查。只读请求交付分级报告，治理评审由 Reviewer 提交 verdict 和交接。获准的新增整改由 Planner 按 REQ 去重建单，全部登记后 Executor 才修复。已有任务按原单退回。需求与设计用 requirements-cw。
---

# CallWarden 独立代码审查

获准新增整改时，按图谱选靶、只读审查、Planner 建单、Executor 修复四阶段严格串行。只读请求止于阶段一。已有治理任务审查后按「治理评审」交接。Reviewer 不建单、不改代码、不代领步骤。

## 开工预检

在宿主搜索 MCP 工具，按 `get_active_workspace`、`task_create`、`task_next_step`、`task_report_step` 等后缀匹配。不可用见「工具不可用兜底」。只读请求不注册、不刷新。

按动作查安装时注入的 `references/cw-gates.md`（源码 `../../kernel/cw-gates.md`），前置缺失阻断相应动作。治理前先按 G1 核 canonical 绑定，按 G2 由实际角色通过 daemon RPC `agent.register` 注册本人五字段身份，核独立性与当前授权。

## 图谱驱动选靶

### S0 数据卫生

- 用 `get_status()` 核当前仓 `workspace_instance_id` 与 schema。`get_stats()` 是全局计数。查 `get_code_health_check(severity="high")` 的 `DANGLING_CALLS`，用已解析边估算影响面。
- 对照近期改动符号的 `get_file_symbols` 行号与源码。滞后时只在获授权的刷新流程使用 `build_graph`。未刷新标 `graph stale`，仅据 qname 与拓扑排序，禁用图上行号或内容定位。
- 覆盖率、变动频次和耦合等维度缺失时记录 `N/A` 和原因，不用 0 代替。

### S1 多源生成候选（禁止单源定靶）
至少交叉以下 3 类，逐条保留返回的 `qualified_name` 与数值：
- **影响面**：`get_impact(qname, max_depth=3)` 上游半径、`get_callers` / `get_callees`、`get_call_chain_down` 下游链、`blast_radius` / `cross_layer_impact`（需从 `get_file_symbols` 取 `symbol_hash`）。
- **枢纽度**：`get_most_coupled_functions`、`get_call_heatmap(group_by="module")`、可用时 `get_coupling_analysis` / `get_module_call_stats`。
- **自身复杂度与风险史**：`get_complexity_hotspots` / `get_largest_functions`、`get_symbol_issues` / `defect_correlation`、可用时 `evolution_frequency` / `churn_analysis` / `get_test_coverage_summary`。

### S2 噪声过滤
1. **只保留目标语言的模块前缀**（Rust 仓为 `lib::`），排除 `scripts.` / `docs.` / `tests.` 等跨仓、历史备份、工具脚本前缀。
2. **同名通用方法聚合是假枢纽**：`starts_with`(1700) / `contains`(1458) / `insert` / `open` / `execute` 这类入度虚高，必须用 `qualified_name` + `get_file_symbols` 回查真实文件路径后才能计入。
3. **跨语言同名误连属非法边**：实锤 `lib::core::error_isolation::methods.SafeExecutor.execute` 的 262 个上游里绝大多数是 `scripts.code_graph.*` Python 函数。只统计 caller 与 target **同语言、同仓、同模块族**的关系，其余剔除后再算半径。
4. **`total_upstream=0` ≠ 没有调用者**：trait object 动态分发与悬空边都会让解析上游为 0（实锤 `syslog_plugin.detect` 为 0）。只能表述为「图证据不足以证明其高影响」，不得反推「该函数无调用、可随意改」。
5. 结论必须**回读源码**复核；图只用来排序与定影响面，不代替读码，也不构成保真判据。

### S3 排序与产出
按「影响半径 × 自身复杂度 × 模块热度 × 测试缺口」给出 **Top 3 候选表**，每行写明：qname、文件、上游数、行跨度/热度、各维度数值或 `N/A`、入选/落选理由。选定 Top1 后，在阶段一报告开头固定写一段：

```
本轮靶点：<file / qname>
图证据：impact=<n> 上游（depth=3），heat=<n> calls，line_span=<n>，graph=<fresh|stale>
落选候选：<...> 及原因
未用维度：<...>（N/A，原因）
```

**降级**：图工具整体不可用时，退回目录轮询，但必须在报告显式声明「本轮未做图驱动选靶」，不得默认省略。

## 阶段一 · Reviewer 只读审查

不调用写工具、不改源文件。回读源码核 correctness、安全、可维护性、性能与真实测试覆盖，按下表一次给全量反馈。

| 优先级 | 核查重点 |
| --- | --- |
| 🔴 blocker | 注入、越权、数据丢失或损坏、竞态、死锁、破坏 API 合同、关键异常漏处理 |
| 🟡 suggestion | 输入校验、命名与逻辑、重要测试缺口、N+1 与多余分配、重复代码 |
| 💭 nit | 格式、名称微调、文档与可选替代方案 |

先写选靶证据与总体风险，指出值得保留的实现。每条行动项附 `{severity, file, line, symbol, category, req, problem, why, suggestion}`、调用链或复现依据、修复判据。优先据目标仓 `.design/<feature>/ac-map.md` 与 `task-map.md` 回查 REQ，无法对应填 `REQ-GAP`。明确未验证路径与下一步。

### 治理评审

在同一任务、步骤、代码和合同版本上，独立 Reviewer 核对共享 G2.1、快照、视图、身份、lease 和 fencing 后提交 verdict。`PASS` 对应 `pass`，`BLOCKED` 对应 `block` 且发现非空。每条 `findings` 的 `subject` 标 `owner_route=executor` 或 `owner_route=planner`，包括 PASS 中的建议。单独核对 verdict 和 `reviewer_pass` 或 `reviewer_blocked` 交接回执并释放本人租约。

退回只复读原任务由 daemon 追加的 `fix_defect`，不重复建单。裁决退回继承的 PASS findings 可为空，新发现沿 `source_handoff_event_id` 查 `reason`、归属及证据。计划缺陷由 Executor 复查后交内部 Planner 修订，保留原步骤未完成。入口缺失时报告治理阻塞。

## 阶段二 · Planner 获准登记独立新目标

先核已有任务，以下建单和映射仅适用于去重后的新目标。

**建单格式契约见 `references/cw-gates.md` §G6**（与 requirements-cw 共用同一份）。下面是审查侧的实例：

```
task_create(
   title       = "<相对路径>:<符号> <category> <一句话结论>",
   description = "REQ-xx | <severity>\n问题：<problem>\n原因：<why>\n建议修复：<suggestion>",
   steps       = [{ action:"fix", target_file:"<相对路径>", target_symbol:"<符号名，无则空串>",
                    check_items:"1) <可观察断言>\n2) <回归/失败分支用例>" }],
   creator     = "agent"
)
```

- 用 `get_active_workspace` 确认权威配对。`task_create` 优先省略工作区参数，确需显式传入时仅用 `task_db_workspace_id` 和配对的 `workspace_instance_id`，禁止使用 `registry_workspace_id`。
- 按 G6 以路径和符号定位，description 首行 `REQ-xx` 或 `REQ-GAP`。`steps` 非空，`check_items` 为字符串。同文件同根因的 nit 可合并列多步，🔴 和 🟡 各自独立建单。
- 逐一核回执，记录条目与 task_id，在已有 `task-map.md` 追加 REQ ↔ 卡片 ↔ task_id。说明跳过的无动作项。整批任务 ID 与首行 REQ 全部核对后才进入修复。

## 阶段三 · Executor 修复（所有任务单创建完成后才启动）

Executor 按 G2 核本人身份，`agent_session_id` 须等于 `identity.session_id`。按 G3 从 `task_get_role_prompt` 动态取 `role_contract_prompt_hash`，核 `contract_claim` 的 skill 与版本。写前核最新派工、合同、本人 lease 和 fencing，用毕释放。

1. 按 🔴 → 🟡 优先级调用 `task_next_step(task_id, agent_session_id, identity, contract_claim, agent_instance_id)`。领取成功返回 `role_contract`（Task Envelope），其 `forbidden_paths` 明禁 `task.apply` / `task.close` / `task.supersede`，必须遵守。
2. 若返回 `guardrail_alert(decision=block)`：核实原因后仅按授权用 `task_resolve_block(task_id, step_id, resolution)` 恢复步骤，不得越权改写；仅在 `allowed_edit_scope` 内修改代码。
3. G4 按原 `name`、`root_path` 调 `register_workspace` 刷新并核 `snapshot_id`。G5 复核单文件白名单。按真实结果上报，成功示例 `task_report_step(task_id, step_id, result="<改动与验证结果>", success=True, identity=<同一身份>, snapshot_id=<G4 读回值>)` —— **不带 `changes`**。失败时复读原步骤与权威投影，保留失败证据。
4. 成功后核对上报回执及固定提交，提交 `executor_ready_for_review`，复读 `review_pending` 后交独立 Reviewer。只有独立 Adjudicator 凭同版 PASS、必需验收证据、本人身份及投影指定的 reviewer 作用域 lease 和 fencing 执行 `task_apply` / `task_close`。逐次读回，`applied_pending_close` 只续跑 close，`closed` 与 `completed` 同时成立才报关单。
5. **收尾**：输出「审查 → 建单 → 修复」总结，逐条列 task_id 与状态；状态未到 `review` 的必须如实标注，不得写成已闭环。

## 工具不可用兜底

- 按共享门禁「错误码速查」补前置。写入响应不明先核任务和事件，按幂等规则恢复，禁止直连 SQL、改库或绕过门禁。
- callwarden 系工具查不到时，记录连接器和会话加载缺口，交内部维护。若本轮无法恢复且项目允许 CLI 建单，可由已获授权的 Planner 用 `cw.py task create` 走**同一后端**完成阶段二（canonical 规则完全相同）；阶段三缺结构化身份时不得用裸 CLI 冒充 claim/report，禁止先修后补。保留实际登记回执，未推进项如实说明，待获授权的 Executor 正式领取。项目限定纯审查时止于报告。
