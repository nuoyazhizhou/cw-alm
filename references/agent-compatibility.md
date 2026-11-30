# Agent 兼容性清单：跨宿主技能安装资料

> 目的：为 `tools/mount.py` 的适配表扩展提供**逐 agent 查证过的真实路径**，避免按产品名猜目录。
> 资料分级：**[官方]** = 厂商官方文档；**[第三方]** = 社区/媒体；**[待验证]** = 资料有冲突或本机未安装，需实机确认。
> 采集日期：2026-11-29。agent 迭代快，路径可能变化，使用前复核。

---

## 核心发现：`~/.agents/skills/` 是正在形成的通用落点

多个互不相关的 agent 都认这个路径，且格式同为 `SKILL.md` + YAML frontmatter（agentskills.io 开放标准）：

| Agent                              | 全局 `~/.agents/skills/`                                    | 项目 `.agents/skills/` |
| ---------------------------------- | ----------------------------------------------------------- | ---------------------- |
| Codex（OpenAI）                    | ✅                                                           | ✅                      |
| Gemini CLI（Google）               | ✅（别名，优先于 `~/.gemini/skills/`）                       | ✅（别名）              |
| Antigravity App（Google）          | —                                                           | ✅（默认）              |
| OpenCode                           | ✅（也认 `~/.config/opencode/skills/`、`~/.claude/skills/`） | ✅                      |
| Kimi Code（月之暗面）              | ✅                                                           | ✅                      |
| Deep Code（第三方，DeepSeek 生态） | ✅                                                           | ✅                      |

**对本仓的意义**：当前 `mount.py` 只把技能投到 `~/.workbuddy/skills/`。若要支持多 agent，**最高杠杆的一步是同时投影到 `~/.agents/skills/`**——一次改动覆盖上表所有 agent，而不是逐个适配。

---

## 按厂商/模型公司整理的 agent 清单

### Anthropic

| Agent       | 全局 skills 路径           | 项目 skills 路径            | 指令文件                                | 等级   |
| ----------- | -------------------------- | --------------------------- | --------------------------------------- | ------ |
| Claude Code | `~/.claude/skills/<name>/` | `<project>/.claude/skills/` | `~/.claude/CLAUDE.md`；也读 `AGENTS.md` | [官方] |

- 支持 `CLAUDE_CONFIG_DIR` 覆盖 `~/.claude` 位置。
- Windows 下 `~/.claude` = `%USERPROFILE%\.claude`。
- 官方资料：https://docs.anthropic.com/en/docs/claude-code/claude-directory

### OpenAI

| Agent     | 全局 skills 路径      | 项目 skills 路径  | 指令文件                                       | 等级   |
| --------- | --------------------- | ----------------- | ---------------------------------------------- | ------ |
| Codex CLI | `~/.agents/skills/` ⚠️ | `.agents/skills/` | `~/.codex/AGENTS.md`（可由 `CODEX_HOME` 覆盖） | [官方] |

- ⚠️ 注意：官方当前文档写的是 `~/.agents/skills/`，**不是** `~/.codex/skills/`。本仓 `mount.py` 的 `--host codex` 目前只注入 `AGENTS.md`、不投技能包，与此一致但可利用 `~/.agents/skills/` 补齐。
- 官方资料：https://developers.openai.com/codex/customization/overview

### Google

| Agent                   | 全局 skills 路径                                        | 项目 skills 路径                                      | 等级            |
| ----------------------- | ------------------------------------------------------- | ----------------------------------------------------- | --------------- |
| Gemini CLI              | `~/.gemini/skills/` 与 `~/.agents/skills/` **均被读取** | `.gemini/skills/` 或 `.agents/skills/`                | [官方/本机实测] |
| Antigravity App         | `~/.gemini/config/skills/`                              | `<workspace>/.agents/skills/`（兼容 `.agent/skills`） | [官方]          |
| Antigravity CLI (`agy`) | 第三方称 `~/.gemini/antigravity-cli/skills/`            | 同 App                                                | [待验证]        |
| Antigravity IDE 扩展    | 官方文档未抓到（JS tab）                                | 同 App                                                | [待验证]        |

- **关键**：Antigravity 的目录名是 `~/.gemini/...`，**不含 antigravity**——按产品名猜路径必然写错。
- Antigravity 有 4 种 surface：App（v2.5+）、CLI `agy`（v1.2+）、IDE 扩展、SDK；App/CLI 共用 `~/.gemini/config/` 下的 skills/MCP/hooks。
- 官方资料：https://antigravity.google/docs/skills , https://geminicli.com/docs/cli/using-agent-skills

### AWS

| Agent | 全局 skills 路径  | 项目 skills 路径 | 指令文件                         | 等级   |
| ----- | ----------------- | ---------------- | -------------------------------- | ------ |
| Kiro  | `~/.kiro/skills/` | `.kiro/skills/`  | `~/.kiro/steering/`、`AGENTS.md` | [官方] |

- Kiro 还有独立的 steering 体系（`.kiro/steering/`，支持 always/fileMatch/manual）、powers、hooks。
- Kiro 专属的 agent 工具声明、身份注册和派工注意事项见 [docs/kiro.md](../docs/kiro.md)。
- 官方资料：https://kiro.dev/docs/skills , https://kiro.dev/docs/cli/chat/configuration

### OpenCode（开源，SST）

| Agent    | 全局 skills 路径                                                         | 项目 skills 路径                                            | 等级   |
| -------- | ------------------------------------------------------------------------ | ----------------------------------------------------------- | ------ |
| OpenCode | `~/.config/opencode/skills/` + `~/.claude/skills/` + `~/.agents/skills/` | `.opencode/skills/` + `.claude/skills/` + `.agents/skills/` | [官方] |

- 同时认 6 个路径，`.agents/skills/` 是其中之一。
- 官方资料：https://opencode.ai/docs/en/skills

### 腾讯

| Agent     | 全局 skills 路径                                      | 项目 skills 路径 | 等级            |
| --------- | ----------------------------------------------------- | ---------------- | --------------- |
| WorkBuddy | `~/.workbuddy/skills/`                                | —                | [官方/本机实测] |
| CodeBuddy | `~/.codebuddy/`（本机仅 diagnostics/logs，无 skills） | —                | [本机实测]      |

- WorkBuddy 另有专家团机制：`~/.workbuddy/plugins/marketplaces/my-experts/plugins/` + `cache/`，元数据目录 `.codebuddy-plugin/`（历史名，兼容 `.workbuddy-plugin/`）。

### 阿里

| Agent           | 全局 skills 路径                                | 项目 skills 路径 | 等级       |
| --------------- | ----------------------------------------------- | ---------------- | ---------- |
| Qoder（国际版） | `~/.qoder/skills/` **+ `~/.agents/skills/`**    | `.qoder/skills/` | [本机实测] |
| Qoder CN        | `~/.qoder-cn/skills/` **+ `~/.agents/skills/`** | `.qoder/skills/` | [本机实测] |

- ✅ **实机验证结论（2026-11-29）**：两个版本**都同时读取**各自专属目录与 `~/.agents/skills/`。此前"三套资料冲突"实为误判——它们不是互斥选项，而是叠加关系。命令名分别为 `qoder`（国际版）与 `qodercn`（国内版）。

### 月之暗面

| Agent         | 全局 skills 路径    | 项目 skills 路径  | 配置目录                                     | 等级     |
| ------------- | ------------------- | ----------------- | -------------------------------------------- | -------- |
| Kimi Code CLI | `~/.agents/skills/` | `.agents/skills/` | `~/.kimi-code/`（旧 Python 版为 `~/.kimi/`） | [第三方] |

- Kimi Code 是独立 TypeScript CLI（v2.7.2, 2026-11），非 Claude Code 外壳；API key 只从 `~/.kimi-code/config.toml` 读。
- 官方资料：https://www.kimi.ai/zh-hant/resources/kimi-code-introduction

### 智谱 / DeepSeek（"模型厂商"而非"独立 agent"）

| 名称                                        | 实质                                                                                      | 技能路径                                                                                       | 等级               |
| ------------------------------------------- | ----------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- | ------------------ |
| GLM Code（智谱）                            | **Claude Code 外壳** + `ANTHROPIC_BASE_URL` 指向 `https://open.bigmodel.cn/api/anthropic` | 复用 `~/.claude/skills/`                                                                       | [第三方，多源一致] |
| DeepSeek Code / deepseeker-code / Deep Code | 多个第三方开源项目，名字混乱                                                              | 各自不同：`~/.deepseeker-code/skills/`、`~/.deepcode/skills/` 等，部分也认 `~/.agents/skills/` | [待验证]           |

- **重要判断**：GLM Code 这类"模型网关 + 现成 agent 外壳"的模式，**不需要单独适配**——它天然复用宿主 agent 的技能目录。真正要适配的是独立 CLI/IDE。

---

## 本机实机验证结果（2026-11-29）

已安装：`codex` 0.172.0、`gemini` 0.71.1、`kimi` 2.8.1、`opencode` 2.4.2、`claude` 2.1.332、`qoder` 1.1.98、`qodercn` 1.1.100。
- Claude Code 的 npm 包装器在本机因可选依赖落地失败而无法直接安装，已用官方 tarball 手工拼装，版本与 npm 最新一致。
- Antigravity CLI **未装成**：winget 下载 `storage.googleapis.com/antigravity-public/...` 超时（`0x80072ee2`），官方 `install.ps1` 域名也连不上。需换网络环境。

用唯一 marker 的 `SKILL.md` 交叉测试：

| Agent        | `~/.agents/skills/` | 专属目录                | 结论     |
| ------------ | ------------------- | ----------------------- | -------- |
| Qoder CN     | ✅                   | `~/.qoder-cn/skills/` ✅ | 两者都读 |
| Qoder 国际版 | ✅                   | `~/.qoder/skills/` ✅    | 两者都读 |
| Gemini CLI   | ✅                   | `~/.gemini/skills/` ✅   | 两者都读 |

`~/.agents/skills/` 作为通用落点已得到本机实测支持。Qoder CLI 启动时会尝试调用 `reg.exe`，被本机安全策略拦截，但不影响 `skills list` 结果。

## 待用户安装后实机验证的清单（按优先级）

用户可下载安装以下 agent，装完我本地探测确认路径。优先级按"对适配表价值"排序：

| 优先级          | Agent                    | 要验证什么                                                                                       | 为什么重要                                    |
| --------------- | ------------------------ | ------------------------------------------------------------------------------------------------ | --------------------------------------------- |
| P0              | Antigravity CLI (`agy`)  | CLI 的全局 skills 路径到底是 `~/.gemini/antigravity-cli/skills/` 还是 `~/.gemini/config/skills/` | 官方文档 JS tab 抓不到；且证明"目录名≠产品名" |
| ~~P0~~ ✅ 已验证 | Qoder（国内版 + 国际版） | 三个路径实为叠加：`~/.qoder-cn/` 或 `~/.qoder/` **都读**，且都读 `~/.agents/`                    | 资料冲突已解决，中国区主力 agent              |
| P1              | Claude Code              | 已安装 2.1.332；`~/.claude/skills/` 未非交互验证（无 `skills list` 命令）                        | 开放标准源头，多数 agent 兼容它               |
| P1              | Codex CLI                | 已安装 0.172.0；CLI 未提供 `skills list`，`~/.agents/skills/` 由 Qoder/Gemini 实测证实           | 决定本仓是否该新增 `~/.agents/skills/` 落点   |
| P1              | Kimi Code CLI            | 已安装 2.8.1，`doctor` 正常；`~/.agents/skills/` 未非交互验证                                    | 中国区独立 CLI 代表                           |
| P2              | Kiro                     | `~/.kiro/skills/` 实机确认                                                                       | 独立路径，适配成本高，确认后再决定是否支持    |
| P2              | OpenCode                 | 已安装 2.4.2；6 个路径是否都读未非交互验证                                                       | 若属实，投 `~/.agents/skills/` 即可覆盖       |
| P3              | GLM Code / DeepSeek 系   | 确认是否只是模型网关、无独立 skills 目录                                                         | 决定要不要为它们单独适配                      |

**验证方法**（装完后我执行）：
1. 在各候选目录放一个带唯一 marker 的测试 skill；
2. 启动对应 agent，用其 `/skills list` 或等价命令确认被发现；
3. 或在 agent 会话里问"列出你看到的 skills"，核对 marker 出现。

---

## 对本仓 `mount.py` 的启示（待决策，未改代码）

1. **最高杠杆**：新增 `~/.agents/skills/<pkg>/` 作为通用落点，一次覆盖 Codex/Gemini/OpenCode/Kimi/Deep Code/Antigravity(workspace)。
2. **适配表结构**：每 agent 一条配置，字段 = 配置目录路径（支持环境变量）+ 标记文件（检测是否真装）+ 技能子目录名 + 是否需要 `AGENTS.md` 注入。
3. **路径不能按产品名猜**：Antigravity→`~/.gemini/`、Codex→`~/.agents/`、Qoder CN→`~/.qoder-cn/`，三个反例。
4. **平台差异**：`~/.xxx` 在 Win/Mac/Linux 都成立；`WORKBUDDY_CONFIG_DIR`、`CODEX_HOME`、`CLAUDE_CONFIG_DIR`、`XDG_CONFIG_HOME` 由 `os.environ` 读取。
5. **检测信号分层**：环境变量 > 运行时标记文件 > 目录存在（空壳会误判，见 mount.py 的 `trae_installed()`）。
