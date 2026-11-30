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
| WorkBuddy 专家团 | `~/.workbuddy/plugins/marketplaces/my-experts/plugins/callwarden-alm/` + `plugins/cache/my-experts/callwarden-alm/<ver>/` | `python tools/mount.py --apply --host expert` |
| 独立 agent 会话 | 从仓库或分发目录读取角色文件与规程 | [角色包入口](experts/callwarden-alm/README.md) |
| OpenAI Codex | `~/.codex/skills/<pkg>/`（技能本体）+ `~/.codex/AGENTS.md` 注入段 | `powershell -File skills/<pkg>/install.ps1` / `python tools/mount.py --apply --host codex` |
| Codex 原生专家团 | `~/.codex/agents/callwarden-alm-*.toml` + `~/.codex/skills/callwarden-alm/` | `python tools/mount.py --apply --host codex-expert` |
| Claude Code | `~/.claude/skills/<pkg>/` | `powershell -File skills/<pkg>/install.ps1` |
| Trae CN | `~/.trae-cn/skills/<pkg>/`（标记文件存在才装） | `python tools/mount.py --apply --host trae` / `powershell -File skills/<pkg>/install.ps1` |

WorkBuddy 原生挂载同步市场目录和版本化 `cache/`，并自动把专家登记到
`my-experts/.codebuddy-plugin/marketplace.json`。新会话从缓存副本加载专家包。
`mount.py` 已按 `plugin.json` 的 version 自动算出 cache 目录名。

> **注册是专家中心可见的前提**：只投影文件而不写 `marketplace.json`，包在磁盘上
> 但「我的专家」里看不到（宿主会标 `.orphaned_at`）。`--apply --host expert` 已包含
> 注册步骤；`--check --host expert` 也会校验注册条目，未登记时报漂移而非假 OK。
> 注册采用幂等合并，不会覆盖 `marketplace.json` 中其他专家的条目。

卸载用 `--uninstall`，只支持 `--host expert|trae`，且与 `--apply`/`--check` 互斥
（`--check` 是只读契约，不能静默删文件）。`skills`/`codex`/`all` 会被拒绝——这些落点
还没有完整卸载语义，若只清一半却报成功，比直接报错更危险。

- `--uninstall --host expert`：删除 market + cache 两个落点，并从注册表移除本包
  （有他人条目时保留他人、只删本包）；卸载后 `--check` 应报三处全缺。
- `--uninstall --host trae`：删除 `~/.trae-cn/skills/` 下本仓的 4 个技能目录；
  不依赖 Trae 标记文件，目录残缺时也能清残留。

两者都幂等，可重复执行；再 `--apply` 可完整恢复。

> **宿主会消费 market 端的 `settings.json`**：WorkBuddy 认领 Team 型专家团时读走
> `settings.json`（主理人绑定）来确定用哪个 agent 带队，这是加载成功的标志。
> `--check` 只在 cache 副本存在且逐字节等于仓内源时放行这种缺失；若 cache 也丢了
> 或被改，仍报漂移，不会掩盖真问题。

> `--host` 的取值表示「装哪一类目标」，不是「装到哪个产品」：`skills` 与 `expert`
> 都写进 `~/.workbuddy/`，只是产物类型不同（技能包 / 专家团）；`codex`、`codex-expert`、
> `trae` 才是按产品/入口命名的落点。传 `workbuddy`、`codebuddy` 会报 `invalid choice`。
> 包内 `.codebuddy-plugin/` 只是元数据目录的历史叫法，与安装到哪个宿主无关。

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
