# 运行规程：短任务模式（worker 反复回收场景）

- **日期**：2026-11-27 晚 至 2026-11-28
- **触发任务**：REQ-07 DB 写路径优化（T-1795773359203-146ba600，五 step 单）
- **结论**：整单派工改为「每轮一个 step」的短任务模式后，worker 连续稳定完成 step③④⑤ 并正常退出；本记录沉淀为该团长任务派工的默认运行方式。

## 一、问题（2026-11-27 夜间实测）

| 现象 | 数据 |
|---|---|
| worker 运行时被平台回收 | executor 4 次、tester 1 次（idle/alive 无 live task，或 PacRpcClient 5000ms 超时 failed） |
| 单次回收损失 | 20-40 分钟未提交工作（整单派工时半成品全停在工作树） |
| 客户端崩溃 | WorkBuddy 因资源压力崩溃一次；executor 失败签名均为 `PacRpcClient request timed out after 5000ms` |
| 峰值来源 | cargo 默认并行编译 rustc 内存峰值可达 5-10GB，叠加 WorkBuddy 多 worker 会话 |

## 二、短任务模式规则（主理人派工侧）

1. **每轮只派一个 step**：完成即 commit + `cw task report` + 回报主理人；后续 step 不顺手做，等下一轮派工。
2. **唤醒消息 = worker 的唯一上下文**：worker 被唤醒后只看最新消息。每次唤醒必须自带完整状态——已完成 step 与 commit hash、工作树半成品的文件与规模（如 `fs_handlers.rs +113/-98`）、待做清单、治理约束，按「新派工」标准写，不引用对话历史。
3. **半成品先复核再继续**：唤醒后第一步 `git diff` 复核残缺逻辑，语义敏感点逐项确认（本轮重点：symbols 逐行 `last_insert_rowid` 映射、UNIQUE 撞车回查语义不允许被批量改写破坏）。
4. **内存保护**：编译/测试前设 `$env:CARGO_BUILD_JOBS=2`，把 rustc 编译内存峰值从 5-10GB 压到 2-3GB；编译变慢可接受，稳定性优先。
5. **立即保全**：step 的中间产物（如 step② 仅 prepare_cached 部分）也先 commit，缩小半成品暴露窗口——worker 再被回收时损失降为单个 step。

## 三、效果

- step③④⑤ 在短任务模式下连续稳定完成，worker 正常退出（14m41s / 104m40s 等）。
- 回收损失从「整单半成品」降为「单个 step 半成品」，且任意时刻工作树之上有 commit 保底。
- 五 commit 链完整入库：`a7c95da → ef5fc00 → 19ffc12 → 414f1c1 → 1104fcc`，最终 12 卡全 closed。

## 四、治理约束不变

短任务模式只改派工粒度，不放松任何门禁：hunk-level commit、`git add` 白名单精确路径、每步 `cw task report`、不 apply/close（走 reviewer → tester → adjudicator 链）、已关单不触碰、reviewer/executor 身份隔离。

## 五、适用条件与主理人操作要点

**适用**：多 step 长任务；worker 环境不稳定（反复回收/超时）；客户端资源紧张（内存峰值敏感）。

**主理人操作要点**：
- worker 失败后先独立取证再唤醒（`git log/status`、文件 mtime、进程列表），不信自报；
- worker 连续停滞时不要无限等待：取证 → 唤醒 → 若再停滞，换更小任务粒度；
- 区分「worker 死亡」与「daemon 死亡」：前者唤醒 worker，后者走完整 `refresh_shared_runtime.ps1`（注入真实 TaskId，附 `CARGO_BUILD_JOBS=2`）；
- daemon 故障时治理链（report/lease/verdict）阻塞，但 executor 本地编码+测试不阻塞——可让 executor 先推进本地工作，daemon 恢复后补 report。


## 六、固化位置（改这里必须同步改提示词）

本规程是**规则来源**，但真正的执行约束在成员提示词里，两侧必须同步：

| 提示词 | 固化的纪律 |
|---|---|
| `agents/callwarden-alm-team-lead.md` | 短任务派工、自包含唤醒、定时巡检三态判定、防团灭、治理门禁四连坑 |
| `agents/callwarden-alm-executor.md` | 一轮一 step、中间产物 commit、45 分钟哨兵、report 四查 |
| `agents/callwarden-alm-tester.md` | 进程树精确采样、长跑中间状态、OOM 取证 |
| `agents/callwarden-alm-planner.md` | 建单即为短任务粒度、白名单预留 scope 修订说明 |
| `agents/callwarden-alm-reviewer.md` | 一轮一 verdict、证据复算、门禁预查 |
| `agents/callwarden-alm-adjudicator.md` | lease 三元组、证据补账不绕过、状态复读 |

专家包源目录 `C:/git_work/cw-alm/experts/callwarden-alm/` 与安装目录 `C:/Users/wanpi/.workbuddy/plugins/marketplaces/my-experts/plugins/callwarden-alm/` 必须保持字节一致；改完源要同步安装副本并 diff 验证。

## 七、T10-01 实战增补（2026-11-29，9 轮 worker / 30 轮巡检 / 零工作损失）

REQ-07 之后第二次实战（T-1795847624350-48202e98，snapshot_state 内存爆炸修复），暴露了 runbook 第一版没覆盖的四类问题，已回写进第二节/第五节：

| 新场景 | 现象 | 处置（已固化） |
|---|---|---|
| worker 进程退出但完成通知丢失 | `SendMessage` 报"不在团队/无后台 agent"，`TaskOutput` 输出已清理 | 独立取证 git log/status 后**用新 name resume**（`r2/r3/r4/r5/r6`），恢复消息自包含；共 6 次 resume 零损失 |
| 治理门禁四连拒 | E_IDENTITY_* / E_TASK_REPORT_SNAPSHOT_REQUIRED / E_CHANGE_PATH_NOT_ALLOWED / lease 角色错配 | 主理人**读 daemon 源码**定位 schema（`changes` 键名 `file_path`、`if !changes.is_empty()` 放行、权威 snapshot），逐项修正不绕过 |
| 无认领失控进程 | T6 测试二进制 10.6GB→9.1GB→15.88GB 病态增长，压死 daemon | 取证进程树/父进程/命令行后 `taskkill /F /PID` 终止；轻量 `cw daemon start` 恢复 daemon，任务状态零丢失 |
| 快照轮换 | 主理人发布的 snapshot 被 daemon 判 `E_TASK_REPORT_SNAPSHOT_MISMATCH` | 每次 report/verdict 前查 daemon 权威快照，不复用上轮值 |

**采样方法修正（重要）**：旧看门狗用全局 `cargo/rustc/callwarden_core` RSS 求和，并行任务污染出 9.40GB 假峰值；改为**只统计自己 spawn 的进程树 PID** 后，修复实测峰值 0.12GB（修复前同口径 19-22GB）。凡引用历史"21.1GB 爆炸"证据，必须注明采样口径缺陷。

**判据不变**：短任务模式只改派工粒度与巡检节奏，hunk 级 commit、每步 report、不 apply/close、身份隔离、六条件验收一律不放宽。
