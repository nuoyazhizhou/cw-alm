# Kiro 宿主说明

本文记录 cw-alm 安装到 Kiro（`~/.kiro`）后，专家团 agent 的已验证行为和常见故障。
每条结论都注明了验证方式。未验证的内容单独标出。

## 1. 挂载

```powershell
python tools/mount.py --apply --host kiro
python tools/mount.py --check --host kiro
```

挂载会写入：
- 技能：`~/.kiro/skills/{requirements-cw,code-review-cw,test-cw,callwarden-alm}/`
- 角色代理：`~/.kiro/agents/callwarden-alm-{team-lead,planner,executor,reviewer,tester,adjudicator}.json`

挂载后需要重启 Kiro 会话，新技能和代理才会出现。

## 2. Agent JSON 必须声明工具

Kiro 对未声明 `tools` 的 agent 不授予读写或 shell 工具。executor 因此报告“没有可用的文件读取或 shell 工具”，无法执行任何 `cw.py` 命令。

`tools/mount.py` 的 Kiro 分支已生成：

```json
"tools": ["read", "write", "shell"]
```

### 已验证：`allowedTools` 会导致 agent 无法注册

同一个 agent 文件的对照测试结果：

| 写法 | 工作流注册结果 |
|---|---|
| 无 `tools`，无 `allowedTools` | 注册成功，但 agent 没有工具 |
| `tools: [read, write, shell]` + `allowedTools: [read, shell]` | 注册失败：`not registered` |
| `tools: [fs_read, fs_write, execute_bash]` + `allowedTools: [fs_read, execute_bash]` | 注册失败：`not registered` |
| `tools: [read, write, shell]`，无 `allowedTools` | 注册成功 |

结论：**不要在 agent JSON 里写 `allowedTools`**，否则 agent 会被静默跳过，工作流报 `custom agent ... is not registered`。
shell 命令的确认策略暂时只能由 Kiro 的默认行为决定。

### 已验证：注册失败不等于需要重启

`tools` 改为仅保留 `[read, write, shell]` 后，同一会话内立即注册成功，未重启。
工作流注册表会随 agent 文件内容变化，但以前失败后重启过会话，两者的关系未单独验证。

## 3. Executor 领取任务需要的身份

`python cw.py task next` 要求以下身份参数，且必须与 daemon 中已注册的身份完全一致：

| 参数 | 取值规则 |
|---|---|
| `--agent-id` | 注册名，例如 `callwarden-alm-executor` |
| `--agent-instance-id` | 非空，例如 `callwarden-alm-executor-inst`。留空会触发角色独立性门禁的假阳性 |
| `--session-id` | 执行该步骤的会话 ID，即 agent 自己的会话，不是编排会话的 |
| `--model-id` | 当前模型，例如 `claude-haiku-5.5` |
| `--role` | executor 用 `implementer`（AGENTS.md 中 executor 的 runtime 值） |

身份不能跨会话借用。`KIRO_SESSION_ID` 是编排会话的环境变量，executor 不能用它。

### 注册步骤（CLI 没有对应命令）

`cw.py` 没有注册身份的子命令，只能调用 daemon RPC `agent.register`：

```python
import sys
sys.path.insert(0, r"C:\git_work")
from callwarden.server.daemon_client import HttpDaemonRpcClient
client = HttpDaemonRpcClient()
client.call("agent.register", {
    "agent_id": "callwarden-alm-executor",
    "agent_name": "callwarden-alm-executor",
    "workspace_id": 1193,
    "session_id": "<执行 executor 的会话 ID>",
    "model_id": "claude-haiku-5.5",
    "role": "implementer",
    "agent_instance_id": "callwarden-alm-executor-inst",
})
```

`workspace_id` 从 `python cw.py daemon list` 找到 `client_view_root` 为当前仓库的记录，再用 `python cw.py workspace list` 确认它是 `[活动]`。
同一个仓库可能有多条注册记录，例如 1193 和 1194，只能用活动的那条。

注册后 daemon 返回 `status: registered` 才算成功。

## 4. 派工说明要点

派工给 `agent://callwarden-alm-executor` 时，说明里应包含：
- 第 3 节的全部身份参数，原样写出，并要求 executor 不改动。
- 完整的 `task next` 命令，不要只写“领取”。
- 明确禁止使用其他会话的 ID 或 `KIRO_SESSION_ID`。

## 5. 未解决的问题

- `allowedTools` 的正确写法未验证。在找到能通过注册的写法之前，shell 命令是否需要逐条确认，仍未确认。
- 其他五个角色代理（team-lead、planner、reviewer、tester、adjudicator）只验证过 JSON 文件内容，没有逐个验证能否注册和启动。
