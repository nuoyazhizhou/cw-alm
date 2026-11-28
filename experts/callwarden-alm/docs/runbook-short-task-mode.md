# 运行记录：短任务模式（worker 反复回收场景）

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
