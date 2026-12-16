# 专家团派工与交接规程

从可信角色包读 `agents/callwarden-alm-<role>.md` 与同版本文。角色文件只保留职责、独立性与动作入口，重复规程引用本文对应章节。先读「开工能力预检」，治理动作加读「治理入口」，协作加读「派工与回执」。其余按当前动作定位。单角色直接交付请求范围内的结果。仅有角色和本文也可咨询，无须宿主清单或上游仓库。

## 开工能力预检

- **L0 宿主工具**。核对读、写、shell。只读咨询、设计、审查或核验证据可凭可读材料继续，说明未执行、未写入及图谱缺口。认领、提交、执行测试或裁决缺读写或 shell 即 `BLOCKED`。
- **L1 治理通道**。治理前按目标项目规则探测，默认先 MCP（按后缀搜索含延迟加载工具，再调 `task_list`），其次 CLI（canonical 根下 `cw --help` 和 `cw task list --json` 或等价入口）。同一 `dispatch_id` 固定写通道。记录 L0、通道、探针原文、关键输出或错误及 cw 版本或目标 commit。无可用通道或缺必需授权、原件、版本、图证据时阻断相应动作，说明缺口，保留可核实部分。工具参数以当前契约为准。
- 按阶段读已装技能或 cw-alm 的 `skills/<skill>/SKILL.md`。共享门禁按节查源码 `kernel/cw-gates.md` 或已装技能 `references/cw-gates.md`。上游 CallWarden `.agents/skills/cw-task-loop/references/role-protocol.md` 可用时查 §2 状态、§3 计划、§4 退回、§5 交接、§6 决策、§7 命令。角色说明服从目标 daemon 权威、合同与适用协议。

## 治理入口

1. 建单核 G1 canonical 配对及授权。已有任务用精确 `task_id` 取 daemon Role Prompt Bundle（`cw task prompt <task_id> --format llm` 或 `task_get_role_prompt`），逐字用 `prompt.text` 和结构化字段。仅 `role_prompt_compiler_v1` 未声明且 daemon 已返回 exact workspace instance ID 时可回落只读 `cw task next-action <task_id> --workspace-instance-id <id> --json`。禁止推算工作区、本地渲染或直连 SQL。
2. 写前复核投影、绑定、步骤、Task/Role Contract 版本与 hash、快照及范围。按 G2 用本人 `agent.register`，嵌套 identity 含 `agent_id`、非空 `agent_instance_id`、`session_id`、实际 `model_id`、`role`。`agent_session_id` 与注册会话对齐。按 G3 动态取合同声明。受保护动作按当前入口核本人 lease、holder、token 和 fencing counter，凭据只留进程内，用毕同身份释放。通常按 `authorization.lease_role` 取租约。裁决时按以下动作区分，优先于角色文件的概括说明，身份始终是本人 `adjudicator`。
   - **裁决交接**。`task.handoff` 按 `identity.role` 校验。门禁全过记录 `adjudicator_accepted`，获准退回则记录 `adjudicator_returned`。两者均须本人 `adjudicator` 租约及对应 token、fencing counter。复读交接事件和投影后释放该租约。退回须核原任务整改步骤，禁止继续关单。
   - **执行关单**。仅确认同版 `adjudicator_accepted` 后，按投影另取本人 `reviewer` 作用域租约，用新 token 和 fencing counter 依次执行 `apply`、复读 `applied_pending_close`、执行 `close`、复读 `closed/completed` 后释放。恢复到 `applied_pending_close` 时只续跑 `close`，不重复交接或 apply。
3. `READY` 仅指可执行。每次写后复读同任务和事件，分别记录生命周期、工作流、当前与下一角色、动作及阻塞。无回执先对账，按入口幂等规则恢复。交接使用支持的完整 envelope，保存 request/report ID、证据路径和 SHA-256。聊天、归因或现场记录均不能替代事件。
4. `planner_governance_v1` 未声明时，`READY/PLAN`、Planner 角色合同、`planner_ready_for_execution`、`planner_replan_required` 和 `executor_replan_requested` 不可用。保留原绑定，由主理人把技术缺口交内部 Planner 或治理维护路径，声明后按投影重规划。只就业务决策、外部事实、验收或敏感授权升级用户。未经能力声明不伪造等待或派工状态。

## 入口与开工条件

联动由唯一主理人转交原始回执，使用宿主协作工具或独立 agent 会话。已有任务先查当前获准动作。

| 目标 | 负责人和前提 |
| --- | --- |
| 澄清、设计或端到端起步 | Planner 据目标与仓库走 `requirements-cw`，授权后建单 |
| 固定范围和版本的审查 | Reviewer 按 `code-review-cw` 出报告，获准登记的新目标由 Planner 去重建单 |
| 实施 | Executor 一次认领一个冻结步骤并上报 |
| 验收 | Tester 在安全环境按 `test-cw` 维护执行映射、原始日志和 AC 证据 |
| 关单或裁决退回 | 独立 Adjudicator 核单张任务当前动作 |

## 拆分任务与分配所有权

- Planner 按 G5/G6 一目标、一负责人、一 `target_file`，跨文件、多写方、不可单验或实现预计超 45 分钟先拆。每步写明动作、基线、允许与排除路径、断言、验证及独立性。按 AC 或共享测试集分批，持续长测保留完整批次和检查点。
- 在 `task-map.md` 核对已有单、重复、自依赖和环，记录依赖、所有权、可验证的中间版本和放行证据。`blocked-by` 仅为文字。主理人按批核实前序状态及产物，要求到过 review 的批次逐单查回执，已 apply/close 亦计入。
- 同工作区写入默认串行。按真实路径、大小写及目录包含核对步骤、文件、证据和构建输出，每处仅一名活跃写入者。认领、在途修改或外部归属不清时暂停派工。

## 派工与回执

主理人登记唯一 `dispatch_id`、执行会话和宿主句柄。按下表派发或唤醒，宿主不会因本文自动执行隔离。

| 场景 | 会话与核验 |
| --- | --- |
| 冷启动 | Codex 启动各角色子代理（含独立 Reviewer）默认 `fork_turns="none"`（空历史），跨任务必须新会话。其他宿主用等效空上下文或显式新建独立会话，无法隔离则阻断。 |
| 同任务恢复 | 仅当工作区实例、`task_id`、步骤、角色、`dispatch_id`、执行树、代码和合同版本、快照及授权均一致，且 daemon `next_session` 匹配、`must_be_new_session=false` 并通过身份独立性核验，才可续用原会话。 |
| 变更或不明 | 必须新会话时禁止复用。绑定不符、权限过期、版本或来源变化、字段缺失均停用旧上下文，交主理人内部复核，重取原件与投影。未获放行不执行，重派遵守下节。 |

最小交接带目标、角色、派工 ID、角色包与规程来源和版本、canonical 治理根、执行 worktree、`code_revision`、读写边界、依赖放行证据、断言及产物。治理附工作区绑定、`task_id`、`step_id`、Task/Role Contract 和快照引用。恢复附已完成步骤、提交、半成品和待办。

稳定长材料只传接收者可读的路径及 commit、hash 或回执 ID，跨机用相对路径。按角色和当前动作取原件，完整保留并核读相关 findings 全文、来源及证据。引用失效、内容不全或有歧义时补取完整原件，否则阻断。摘要不能代替 daemon prompt、正式交接、证据或每次写前的实时门禁。不重放历史日志，不重复轮询同一状态，保留下节巡检及写后复读。

成员在治理根调用 daemon，在指定树操作文件和测试。每单位回传派工 ID、适用任务和步骤、原件版本、事件回执、状态、阻塞及归属。主理人匹配活动派工和最新投影后才释放范围并交接，迟到消息只对账。

### 单卡单候选工作树与回收

- **归属登记**。一张卡默认只有一个候选工作树、一个写入者。主理人派工前登记候选树绝对路径、分支、负责人（默认 Executor）、基线 commit 与回收人；未登记不得创建或接管，登记后除负责人外无人可写。Reviewer、Tester、Adjudicator 默认新建独立会话且不建树，按交棒绝对路径与冻结 SHA 只读复用；主理会话可贯穿，但禁止同会话切角色自审自裁。
- **冻结交接**。交棒以冻结时点的候选树绝对路径、分支、`code_revision` 与内容 SHA 为准。接棒先核 HEAD、干净状态与目标内容；漂移、路由过期、已关单或身份不符即停办并回报，冻结后候选树再有变更须重新固定版本并复审。
- **只读验收**。只读复用禁止切分支、清理、安装或改动候选；确需写树或无法隔离且获授权时，登记一次性副本或例外树并指定回收人，用后回收。并发名额不足先落回执、释放运行槽，再串行启动独立角色。
- **过期派工**。治理从 canonical 根进入，先复读队列与 daemon 角色提示；过期或已关单派工不重复执行，核对已有记录后按当前投影重派。
- **回归与回收**。关单后主理人默认启动收尾：核 `closed/completed`、无阻塞与在办租约、证据与候选归属、合入权限与目标主分支；已授权的回归与清理自动执行，不重复索权。按路径核已提交、暂存、未跟踪与忽略的交付物，归档可追溯原件与哈希，隔离未审代码、无关改动与敏感材料，已合入须去重。验证目标分支产物与必要回归后，才回收确属本卡、无人使用且无未归档变更的树；禁止强删、批量 prune、误删主树。分别报告已关单、已集成、已回收状态及遗留，失败保留恢复依据；关单不自动授权合并、推送、安装或生产变更。

交棒模板（可直接转发，尖括号字段按实际回执与候选填写，未创建的树不预填）：

```text
请用独立新会话担任 <角色>，只接本棒。派工号=<dispatch_id>，task_id=<task_id>，step_id=<实际步骤>，assignment_id=<实际编号>，前棒=<角色、正式事件与 request_id>。
治理根=<canonical 治理根>；候选树绝对路径=<路径>；分支=<分支或 detached>；目标主分支=<主分支>；基线=<基线 commit>。
code_revision=<完整提交 SHA>；run_revision=<实测提交 SHA>；合同=<Task/Role Contract revision 与 hash>；冻结内容 SHA=<SHA-256>；证据目录=<绝对路径>。
读写边界=<只读复用或白名单路径>；本人身份=<agent_id、agent_instance_id、session_id、model_id、role 自校验>；下一棒=<角色>；下一动作=<动作>。
漂移、路由过期、已关单或身份不符即停办并回报；冻结后候选树再有改动须重新评审。
```

## 短任务巡检和恢复

- 主理人约每 4–6 分钟核状态、派工、进度、工作树和进程。失联或重启先对账，已有回执接续下一动作，未报提交核归属后按原步骤恢复。认领有效、执行可能存活或范围不清时保留预留，确认终止且步骤可领才换 ID 重派。
- 超时报告检查点、提交和余量。长测超 15 分钟报告并留原始输出，Rust 隔离构建输出，按环境限并发。只采样本轮进程树，异常记录命令行、父进程和资源上报。daemon 中断保存最近回执，暂停认领及写入，恢复先对账。连续三轮无进展交主理人处理。

## 评审、验收与退回

全链路固定同一代码、合同与 AC 版本。主理人核专业结论和投影，Tester 验收与 daemon 角色路由分别记录。独立请求固定范围和版本。版本变化保留历史，重做受影响评审与验收。

| 事件或证据 | 下一动作 | 约束 |
| --- | --- | --- |
| 独立 Reviewer 提交 `PASS` | 治理交接 `reviewer_pass` 给 Adjudicator，主理人安排 Tester 验收 | 六条件证据齐全，人工 AC 执行前冻结方法并留证，才放行关单 |
| 已持久化 `reviewer_blocked` 或 `adjudicator_returned` | 复读原任务，派 Executor 核对可领取的 `fix_defect` | 按 `task_id`、来源 verdict、`finding_id` 及当前步骤去重，裁决新发现见「退回追溯」 |
| Tester 证实实现或回归缺陷 | 同版 PASS 且可退回时派 Adjudicator 核验退回，否则按投影 | 保留失败证据 |
| 自动化 AC 缺测试 `GAP` | 同版 PASS 且可退回时派 Adjudicator 核验退回，再由 Executor 领取原任务获准的整改步骤补测试，其余按投影 | 保留 FAIL，超出获准范围时先由 Planner 修订。独立验收获建单授权后由 Planner 去重登记 |
| 缺证、版本漂移或环境中断 | 交 Tester 补证或恢复后重新取证 | 保留原结论和中断原因 |

三轮有效复评未收敛时向用户报告残留发现、改动与投影，技术问题仍由内部处理。相邻事项仅在独立且获准时另立目标。

## 退回追溯

- 同一 `task_id` 内按 `source_verdict_id` 去重，每个来源 verdict 最多对应一个 `fix_defect`。重复收到同一退回时复读已有步骤，重试沿用原 `request_id`。后续复评产生新 verdict 并有效退回时，仍在原任务处理新一轮整改。由 daemon 在匹配退回 handoff 同一事务追加 `fix_defect`，复读来源事件和步骤，禁止手建。入口或投影缺失交主理人记录任务、步骤、verdict、finding 和能力缺口。
- `source_outcome=adjudicator_returned` 时，`source_findings` 只继承最近 Reviewer `PASS` 的原 findings，允许为空数组。逐条查继承项 `subject` 的 `owner_route` 与 `fact`。裁决新发现另查 `source_handoff_event_id` 指向的 `reason` 逐条归属和 `evidence_path`/`evidence_hash`。按 `task_id`、整改 `step_id`、`source_handoff_event_id` 追溯去重，有 `finding_id` 再附带，禁止补造。
- 原因、证据或归属不可核实才记治理缺口，不能默认修实现。`owner_route=executor` 按冻结范围整改。`owner_route=planner` 涉及范围、合同、架构、依赖或 AC 时，Executor 只复查，不写代码、不完成该步。保留步骤和证据，携追溯键、所需能力交内部计划修订。重复领取不产生新授权，引用原缺口事件。
