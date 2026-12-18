# cw-alm · Call Warden ALM 交付层

把「需求 → 契约 → 验收 → 证据」这套 ALM 方法与 callwarden 治理环的**客户端交付层**收成
一个独立仓，供多个宿主（WorkBuddy / Codex / Claude Code / Trae CN）与多个项目共用。

**仓库 = 源，宿主 = 投影。** 任何挂载点与仓库不一致，`tools/mount.py --check` 会报 2。

## 为什么独立成仓

这些内容原先散在 callwarden 仓的 `skills/` 下，只有该仓能用：换一个项目要手抄，换一个
宿主再抄一遍，抄完两边就开始漂。同目录的 `agent-commons` 就是这个状态的样本——它与派生出的
专家包靠人工拷贝维持，副本晚一天生成，当前一致纯属运气。

## 目录

```
cw-alm/
├── kernel/cw-gates.md          门禁唯一事实源（G1–G6），安装期注入各包，包内不留副本
├── skills/
│   ├── requirements-cw/        需求端 R0→R4（澄清→可视化→符号锚定→契约卡→注入）
│   ├── code-review-cw/         审查端（图谱选靶→只读审查→建单，PASS/BLOCKED）
│   ├── test-cw/                验收端（六条件判据 + 八段证据 + 冻结冒烟集）
│   └── callwarden-alm/         团队端（六角色路由 + 派工规程，安装期从 experts/ 注入）
├── experts/callwarden-alm/     六个可跨宿主使用的角色 + 共享派工规程 + WorkBuddy 适配
├── references/                 AGENTS.md 注入段单一源（3 个 snippet，两边共读）
├── tools/
│   ├── check_packages.py       结构自检（frontmatter / references / 门禁单一源 / smoke / 注入）
│   └── mount.py                挂载与漂移检测（--check / --apply）
├── tests/test_packages_guard.py  自检器单测（20 例，hermetic fixture）
├── smoke.target                一行：smoke.txt 的路径基准仓（见下）
└── README.md
```

## 与 callwarden 仓的边界

| 内容 | 所在 | 为什么 |
|---|---|---|
| 本仓：内核、三个客户端技能包、专家团、挂载工具 | `cw-alm` | 与 daemon 无代码耦合，可跨宿主/跨项目复用 |
| `.agents/skills/*`（角色环协议） | **callwarden** | 被 `tests/test_role_prompt_skill.py` 跨产物契约锁定：与 4 份 role 模板、`AGENTS.md`、`docs/agent-usage-guide.md`、`scripts/validate_template_compliance.py` 同源校验。搬走会让该门禁退化成假门禁 |
| daemon / RPC / error code | **callwarden** | 服务端行为 |

六个角色和派工规程可以在支持文件读取的任意 agent 会话加载，统一的启动与交接方式见[角色包入口](experts/callwarden-alm/README.md)。角色技能按来源引用 CallWarden 仓，治理协议与权限由原入口提供。WorkBuddy 可通过宿主适配原生加载同一套文件。

## 挂载矩阵

| 宿主 | 落点 | 命令 |
|---|---|---|
| WorkBuddy 技能 | `~/.workbuddy/skills/<pkg>/` | `python tools/mount.py --apply --host skills` |
| WorkBuddy 专家团 | `~/.workbuddy/plugins/marketplaces/my-experts/plugins/callwarden-alm/` + `plugins/cache/my-experts/callwarden-alm/<ver>/` + `~/.workbuddy/experts/custom/<uid>/experts.json`（当前账号） | `python tools/mount.py --apply --host expert` |
| 独立 agent 会话 | 从仓库或分发目录读取角色文件与规程 | [角色包入口](experts/callwarden-alm/README.md) |
| OpenAI Codex | `~/.codex/skills/<pkg>/`（技能本体）+ `~/.codex/AGENTS.md` 注入段 | `powershell -File skills/<pkg>/install.ps1` / `python tools/mount.py --apply --host codex` |
| Codex 原生专家团 | `~/.codex/agents/callwarden-alm-*.toml` + `~/.codex/skills/callwarden-alm/` | `python tools/mount.py --apply --host codex-expert` |
| Trae CN | `~/.trae-cn/skills/<pkg>/`（标记文件存在才装） | `python tools/mount.py --apply --host trae` / `powershell -File skills/<pkg>/install.ps1` |
| Antigravity | `~/.gemini/config/plugins/callwarden-alm/` | `python tools/mount.py --apply --host antigravity` |
| VS Code Copilot | `~/.copilot/skills/<pkg>/` | `python tools/mount.py --apply --host vscode` |

项目级通用挂载器配置为 `mount.config.json`；宿主清单以
[agent-commons/mount-hosts.json](https://github.com/nuoyazhizhou/agent-commons/blob/main/mount-hosts.json) 为共享事实源。

WorkBuddy 原生挂载同步市场目录和版本化 `cache/`，并自动把专家登记到
`my-experts/.codebuddy-plugin/marketplace.json`。新会话从缓存副本加载专家包。
`mount.py` 已按 `plugin.json` 的 version 自动算出 cache 目录名。

> **注册是专家中心可见的前提**：只投影文件而不写 `marketplace.json`，包在磁盘上
> 但「我的专家」里看不到（宿主会标 `.orphaned_at`）。`--apply --host expert` 已包含
> 注册步骤；`--check --host expert` 也会校验注册条目，未登记时报漂移而非假 OK。
> 注册采用幂等合并，不会覆盖 `marketplace.json` 中其他专家的条目。

> **注册还不够：必须写入「当前账号」的已安装清单**。WorkBuddy 把「我的专家」按 uid
> 隔离在 `~/.workbuddy/experts/custom/<uid>/experts.json`，切换账号不继承。只用文件投影
> + 注册表安装时，另一账号下文件全在、`--check` 全绿，专家中心却看不到——这是假绿。
> `--apply --host expert` 现已把本包幂等加入当前 uid 的清单，`--check` 会校验该条目，
> `--uninstall` 只移除本包条目。当前 uid 取自宿主写入的
> `storage/skeleton/account-snapshot.json` 的 `primary.uid`；未登录（如 CI）则跳过该落点。

每个 `--host` 目标都支持 `--apply`、`--check` 和 `--uninstall`。安装和卸载
与检查模式互斥。卸载时指定目标，例如 `python tools/mount.py --uninstall --host codex-expert`。

- `--uninstall --host expert` 删除 market 和 cache 两个落点、移除本包登记，
  并从当前账号已安装清单移除本包条目。检出 WorkBuddy 占用标记时返回 `2`，
  保留全部落点、注册表和账号清单。卸载保留其他专家条目、其他账号清单及用户注册表元数据。
  卸载后 `--check` 会报告本包缺失。
- `--uninstall --host codex` 移除本仓在 `AGENTS.md` 里的三个注入段，保留其余内容。
- `--uninstall --host codex-expert` 移除本仓安装的原生代理、入口技能和托管角色包，
  保留个人代理、技能和 `AGENTS.md`。
- `--uninstall --host skills`、`trae` 或 `antigravity` 移除对应宿主的本仓包目录。
- `--uninstall --host all` 清理以上目标及下表中已安装的本仓文件，包括宿主标记缺失时遗留的文件。
  先核对 WorkBuddy 占用和 Codex 注入标记，通过后再清理。

卸载可重复执行。重新安装后可用对应的 `--check` 核对文件。

> **宿主会消费 market 端的 `settings.json`**：WorkBuddy 认领 Team 型专家团时读走
> `settings.json`（主理人绑定）来确定用哪个 agent 带队，这是加载成功的标志。
> `--check` 只在 cache 副本存在且逐字节等于仓内源时放行这种缺失；若 cache 也丢了
> 或被改，仍报漂移，不会掩盖真问题。

`skills` 与 `expert` 分别选择 WorkBuddy 的技能包与专家团。`codebuddy` 是下面单列的 CodeBuddy Code CLI 目标。WorkBuddy 专家团沿用其 `.codebuddy-plugin/` 元数据格式。

### 按宿主安装共享角色

下表是 `mount.py` 的宿主落点。原生代理沿用 `callwarden-alm-<role>` 命名，角色正文、派工规程和门禁来自同一份仓库源。只有技能入口的宿主，可以通过 `callwarden-alm` 技能读取角色与交接规程。

| `--host` | 用户目录 | `--project` 子目录 | 安装内容 |
|---|---|---|---|
| `qoder-cn` | `~/.qoder-cn`（`QODERCN_CONFIG_DIR`） | `.qoder` | 技能、原生代理 |
| `qoder` | `~/.qoder`（`QODER_CONFIG_DIR`） | `.qoder` | 技能、原生代理 |
| `claude` | `~/.claude`（`CLAUDE_CONFIG_DIR`） | `.claude` | 技能、原生代理 |
| `cursor` | `~/.cursor` | `.cursor` | 技能、原生代理。Cursor Agent CLI 使用项目目录 |
| `kiro` | `~/.kiro` | `.kiro` | 技能、CLI 的 JSON 原生代理 |
| `opencode` | `~/.config/opencode`（`OPENCODE_CONFIG_DIR`） | `.opencode` | 技能、原生代理 |
| `codebuddy` | `~/.codebuddy` | `.codebuddy` | CodeBuddy IDE 项目技能，Code CLI 技能、原生代理 |
| `grok` | `~/.grok`（`GROK_HOME`） | `.grok` | 技能、原生代理 |
| `cline` | `~/.cline` | `.cline` | 技能 |
| `zed` | `~/.agents` | `.agents` | 通用 Agent Skills，其他读取该目录的客户端也能看到 |
| `kimi-code` | `~/.kimi-code`（`KIMI_CODE_HOME`） | `.kimi-code` | Kimi Code CLI 技能 |
| `zcode` | `~/.zcode` | `.zcode` | 技能 |
| `trae-global` | `~/.trae` | `.trae` | TRAE 国际版技能 |
| `windsurf` | `~/.codeium/windsurf` | `.windsurf` | Windsurf Editor 技能 |
| `qoderwork` | `~/.qoderwork` | — | QoderWork 中外版共用技能 |
| `comate` | `~/.comate` | `.comate` | Comate IDE 技能 |

指定宿主时默认使用用户范围。加 `--project` 将同一套内容安装到指定的现有目录，各模式使用同一个路径。

```powershell
python tools/mount.py --apply --host cursor --project C:\scratch\cw-demo
python tools/mount.py --check --host cursor --project C:\scratch\cw-demo
python tools/mount.py --uninstall --host cursor --project C:\scratch\cw-demo
```

这些目标安装前检查同名自定义文件，卸载只清理可识别的本仓文件。Qoder 中外版的用户目录独立，项目范围共用 `.qoder`。`--host all` 额外处理已识别配置目录或已挂载的上表目标，单宿主命令可直接指定目标。

`--check` 核对磁盘文件和安装清单。验证客户端时，在对应范围的新会话查看技能或代理列表，再尝试指定 `callwarden-alm-team-lead` 跑一个隔离模拟任务。CallWarden 的连接器权限、身份和回执由该客户端运行时验证。

### Codex 原生调用

在仓库根目录安装并检查。

```sh
python tools/mount.py --apply --host codex-expert
python tools/mount.py --check --host codex-expert
```

新开 Codex 会话后，发送 `$callwarden-alm 请 Team Lead 编排这个需求：…`。指定某个角色时，可发送 `$callwarden-alm 用 Reviewer 检查这个提交：…`，也可以直接要求启动原生子代理 `callwarden-alm-reviewer`。

六个原生代理从本仓的共用角色包生成，安装副本包含角色 Markdown 和派工规程。更新源码后重跑安装命令。目标目录默认是 `~/.codex`，也支持自身环境配置的 `CODEX_HOME`。这一安装入口只管理专家团所用文件。CallWarden 治理动作仍由当前会话的连接器和授权决定。 [Codex 自定义代理文档](https://learn.chatgpt.com/docs/agent-configuration/subagents#custom-agents)

`~/.codex/AGENTS.md` 里三段常驻指令的正文只存在 `references/agents-md-snippet-<pkg>.md`，
`install.ps1` 和 `mount.py --host codex` 都读它，不再各存一份。这个收敛修掉了一个真实缺陷：
旧 `install.ps1` 的 code-review 正文用单反引号，被 PowerShell here-string 吃掉，
落到 AGENTS.md 后 Markdown 代码标记全丢；另外两段用双反引号才侥幸写对。
另外，历史 AGENTS.md 是 PowerShell 默认编码写出的 GBK，`mount.py` 兼容读取并统一写回 UTF-8。

## 校验

```bash
python tools/check_packages.py          # 结构自检，三态 0/2/64（需相邻 callwarden 仓）
python -m pytest tests/ -q              # 37 例守卫单测（CI 上 smoke 相关 2 例自动 skip）
python tools/mount.py --check           # 漂移检测（含 codex/AGENTS.md），0=一致 2=漂移 64=用法错
python tools/mount.py --check --host trae  # 只检 Trae CN 技能目录
python tools/mount.py --check-source    # 只校验仓内可合成，不依赖宿主落点（CI 用）
python tools/mount.py --check --json    # CI 解析用
```

WorkBuddy 的专家管理器可在专家市场目录下校验已挂载的包。

```bash
python <expert-manager>/scripts/validate_expert.py \
  ~/.workbuddy/plugins/marketplaces/my-experts/plugins/callwarden-alm
```

## 跨仓依赖：`smoke.target`

`skills/test-cw/references/smoke.txt` 是一份 **FROZEN** 冒烟集（2026-11-22 r2 签字，
6 文件 / 167 例），里面记的是 **callwarden 仓**的测试文件路径。技能包搬到这里后不再与那些
文件同仓，若仍按本仓根解析会把正常跨仓引用全判成断链。

因此用仓库根一行 `smoke.target`（当前为 `../callwarden`）声明基准仓。目标仓不存在时自检器报
`SMOKE_TARGET_MISSING` 并以 2 退出——**不静默跳过**，因为 smoke 是「所有 AC 全绿但主链路已断」
的唯一兜底。声明独立成文件，是为了不改动那份冻结资产。

## 已知债务

1. **两个挂载入口共存（已收敛内容，未合并脚本）**：`mount.py` 管 WorkBuddy、Codex 的
   AGENTS.md 注入段与 Trae 技能目录；`install.ps1` 管 Codex/Claude/Trae 的技能本体拷贝。
   宿主集合有重叠但正文已收敛到 `references/agents-md-snippet-<pkg>.md`，两边读同一份，
   不会再各写一份。团队包的角色文件同样只在 `experts/` 存一份，安装期投影。
2. **专家包版本号停在 1.0.0**：没有安装/更新脚本驱动真实升级，只改 `plugin.json` 版本号会
   制造「市场注册表 vs 包」的静默不一致。
3. **设计溯源留在 callwarden 仓** `.design/skillpkg-guard/` 与 `.design/parking-lot.md`：
   那是该仓的历史记录，不随代码迁移。
