---
name: callwarden-alm
description: 在 Codex 中调用 CallWarden ALM 原生专家，按指定角色执行或由 Team Lead 编排交付。适用于明确叫起 ALM、Team Lead、Planner、Executor、Reviewer、Tester 或 Adjudicator 的任务。
---

<!-- cw-alm:managed-native-entry -->

# CallWarden ALM

用 Codex 的原生子代理工具。默认启动 `callwarden-alm-team-lead`。用户指定单个角色时，启动对应的 `callwarden-alm-<role>`，其中 `role` 可为 `team-lead`、`planner`、`executor`、`reviewer`、`tester` 或 `adjudicator`。

每次派工给出目标项目、任务和当前步骤、已知版本、读写边界、预期回执。已有 CallWarden 治理任务时沿用用户明确给出的任务绑定。子代理开工读取已安装的共享角色文件与派工规程。

需要整团联动时，先让 Team Lead 返回首个可执行派工。若当前子代理不能继续派出子代理，根会话按该派工启动指定角色，并把角色的回执交回 Team Lead。保留每个角色的独立会话和派工 ID。只启动当前阶段所需的角色。

模拟任务只使用模拟数据和模拟回执。缺少要求的原生角色时，报告安装缺口，提示运行 `python tools/mount.py --apply --host codex-expert` 并开启新会话。不要以通用子代理代替请求的原生角色。
