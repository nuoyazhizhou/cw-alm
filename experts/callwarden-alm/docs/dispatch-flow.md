# 派工流程演练

本图用于走查[派工与交接规程](dispatch-protocol.md)的治理交付路径。调度动作仍以规程、上游角色协议和 daemon 回执为准。

```mermaid
flowchart TD
    P["Planner 冻结目标、AC 和依赖"] --> D{"前序已达到放行里程碑、步骤可领、写入范围独占？"}
    D -->|条件未齐| W["保留原派工并对账，暂停写入"]
    W -->|权威状态查明| U["按实际投影恢复当前阶段"]
    D -->|条件齐备| E["Executor 认领一步并上报"]
    E -->|回执确认| R{"Reviewer 的独立结论与回执一致？"}
    R -->|回执不明或不一致| W
    R -->|已确认 block| X{"复读原任务的整改投影"}
    R -->|已确认 pass| T{"Tester 验证同一代码和合同版本"}
    T -->|用例缺口或实现失败| A["Adjudicator 核验退回"]
    A -->|退回回执确认| X
    A -->|入口或回执缺失| W
    T -->|缺证、漂移或环境中断| H["Tester 保留本轮证据，条件恢复后复验"]
    H -->|环境恢复且版本确认| T
    T -->|必需 AC 证据齐全| C["Adjudicator 核对当前动作并执行"]
    X -->|现有实现整改可领| D
    X -->|范围、依赖或合同需修订| P
    X -->|入口或投影缺失| W
    C -->|已 apply，待 close| S["只续跑 close"]
    C -->|确认 closed 和 completed| Z["主理人记录闭环"]
    C -->|授权或回执不明| W
    S -->|确认 closed 和 completed| Z
    S -->|回执不明| W
    Z -->|满足分批门槛且仍有待注入工作| P
```

## 演练场景

| 输入 | 预期动作 |
| --- | --- |
| `Reviewer` 存在 blocker，口头结论为 `BLOCKED` | 按 `overall=block` 准备非空 findings，回执一致后才继续退回路径 |
| 同一 finding 已在原任务下生成可领步骤 | 派 Executor 领取原步骤，保留现有整改关联 |
| Worker 失联，但原 lease 仍有效 | 保留原派工和写入范围，继续核对进程与回执 |
| 已有 PASS，自动化 AC 尚无测试用例 | 保留 `GAP` 和 FAIL，经裁决退回，按获准范围补用例 |
| 用例已存在，执行因临时目录权限中断 | Tester 保留错误和已有证据，环境恢复后在指定版本复验 |
| 同版证据齐全，daemon 为 `applied_pending_close` | 只执行 close，读回 `closed` 和 `completed` 后记闭环 |
| 批内各单均到过 review，其中一单已闭环，且无门禁错误 | 通过本批门槛，按分批上限检查下一批可注入范围 |
