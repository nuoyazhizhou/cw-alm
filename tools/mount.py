# -*- coding: utf-8 -*-
"""挂载本仓的技能包与专家团到各宿主，并检查漂移。

为什么需要它：WorkBuddy 只从固定路径加载（`~/.workbuddy/skills`、
`~/.workbuddy/plugins/marketplaces/*/plugins/*` → `cache`），Trae CN 只认
`~/.trae-cn/skills/<pkg>/`，**仓库本身不能当加载路径**。
于是形态只能是「仓库 = 源，挂载点 = 投影」，而手工拷贝必然漂移——`agent-commons`
与它派生的专家包就是这么漂的（副本晚一天生成，靠运气保持一致）。

`--check` 是主入口：只读比对哈希，不落盘，可进 CI。发现漂移返 2。

用法：
    python tools/mount.py --check              # 只报告（CI 用）
    python tools/mount.py --apply              # 全部宿主写入
    python tools/mount.py --uninstall --host all    # 卸载全部挂载目标
    python tools/mount.py --apply --host expert
    python tools/mount.py --apply --host codex-expert  # Codex 原生代理与调用技能
    python tools/mount.py --apply --host trae  # Trae CN 技能目录
    python tools/mount.py --check --json

退出码（与仓库既有三态一致）：0=一致/成功，2=漂移或前置缺失，64=用法错误。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

EXIT_OK = 0
EXIT_VIOLATION = 2
EXIT_USAGE = 64

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILLS_ROOT = REPO_ROOT / "skills"
GATES = REPO_ROOT / "kernel" / "cw-gates.md"
EXPERT_ROOT = REPO_ROOT / "experts" / "callwarden-alm"

WB_HOME = Path.home() / ".workbuddy"
WB_SKILLS = WB_HOME / "skills"
WB_MARKET = WB_HOME / "plugins" / "marketplaces" / "my-experts" / "plugins"
WB_CACHE = WB_HOME / "plugins" / "cache" / "my-experts"
# 专家中心只读 marketplace.json 注册表；只投影文件不写注册表 = 包在磁盘上但界面不可见。
WB_MARKETPLACE = WB_MARKET.parent
MARKET_MANIFEST = WB_MARKETPLACE / ".codebuddy-plugin" / "marketplace.json"
# 注册表只解决「可发现」，真正决定专家中心是否显示的是「当前账号」的已安装清单。
# 该清单按 uid 隔离，切账号不继承；mount.py 此前不写它，导致跨账号漏装且 --check 假绿。
WB_ACCOUNT_SNAPSHOT = WB_HOME / "storage" / "skeleton" / "account-snapshot.json"
WB_EXPERTS_ROOT = WB_HOME / "experts" / "custom"

# Codex 的 AGENTS.md 注入段也收敛到仓根同一份单一源：
# 以前三个 install.ps1 各存一份正文，改了技能却忘了改常驻指令是常态。
CODEX_HOME = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser().resolve()
CODEX_AGENTS = CODEX_HOME / "AGENTS.md"
SNIPPETS = REPO_ROOT / "references"

# Trae CN 与 install.ps1 同口径：宿主未真实安装就不装，避免在没装 Trae 的机器上
# 把 --check 变成一片假红。判据不能只看目录存在——~/.codex 空壳就是反例（只有
# 一个隐藏标记文件，没有 AGENTS.md / skills）。argv.json 等配置文件由 Trae 自身
# 写入，任一存在才说明宿主真的初始化过；版本差异下文件名可能增减，故用 any。
TRAE_HOME = Path.home() / ".trae-cn"
TRAE_SKILLS = TRAE_HOME / "skills"
TRAE_MARKERS = ("argv.json", "plugin-config.json", "installed-plugins.json")

AGY_HOME = Path.home() / ".gemini"
AGY_PLUGINS = AGY_HOME / "config" / "plugins"
AGY_EXPERT_DIR = AGY_PLUGINS / "callwarden-alm"


def trae_installed() -> bool:
    """Trae 是否真实安装：目录存在且有自身写入的配置文件。"""
    return TRAE_HOME.is_dir() and any((TRAE_HOME / m).is_file() for m in TRAE_MARKERS)


def antigravity_installed() -> bool:
    """Antigravity 是否真实安装：~/.gemini/config/plugins 或 ~/.gemini/antigravity 存在。"""
    return AGY_PLUGINS.is_dir() or (AGY_HOME / "antigravity").is_dir()

PACKAGES = ("requirements-cw", "code-review-cw", "test-cw")
# 专家团的角色文件不能复制进 skills/（否则「仓库=源」退化成两份说明），
# 因此单独成包、安装期从 experts/ 投影——与 kernel 门禁同一套注入机制。
TEAM_PACKAGE = "callwarden-alm"
SKILL_PACKAGES = PACKAGES + (TEAM_PACKAGE,)
ASSET_DIRS = ("references", "scripts", "assets")
EXTRA_FILES = ("README.md",)
GATES_NAME = "cw-gates.md"
EXPERT_NAME = "callwarden-alm"
EXPERT_PLUGIN = Path(".codebuddy-plugin") / "plugin.json"
EXPERT_ROLES = ("team-lead", "planner", "executor", "reviewer", "tester", "adjudicator")
CODEX_EXPERT_SKILL = REPO_ROOT / "tools" / "codex" / "SKILL.md"
CODEX_AGENT_MARKER = b"# Managed by cw-alm tools/mount.py\n"
CODEX_SKILL_MARKER = b"<!-- cw-alm:managed-native-entry -->"
PORTABLE_MARKER = b"<!-- cw-alm:managed-host -->"


@dataclass(frozen=True)
class HostProfile:
    user_dir: str
    project_dir: str | None
    label: str
    config_env: str = ""
    agent_format: str = "markdown"


PORTABLE_HOSTS = {
    "qoder-cn": HostProfile(".qoder-cn", ".qoder", "Qoder CN 技能和原生代理", "QODERCN_CONFIG_DIR"),
    "qoder": HostProfile(".qoder", ".qoder", "Qoder 国际版技能和原生代理", "QODER_CONFIG_DIR"),
    "claude": HostProfile(".claude", ".claude", "Claude Code 技能和原生代理", "CLAUDE_CONFIG_DIR"),
    "cursor": HostProfile(".cursor", ".cursor", "Cursor 技能和原生代理"),
    "kiro": HostProfile(".kiro", ".kiro", "Kiro 技能和 CLI 原生代理", agent_format="kiro"),
    "opencode": HostProfile(".config/opencode", ".opencode", "OpenCode 技能和原生代理",
                             "OPENCODE_CONFIG_DIR", "opencode"),
    "codebuddy": HostProfile(".codebuddy", ".codebuddy", "CodeBuddy IDE 项目技能、Code CLI 技能和原生代理"),
    "cline": HostProfile(".cline", ".cline", "Cline 技能", agent_format=""),
    "grok": HostProfile(".grok", ".grok", "Grok Build 技能和原生代理", "GROK_HOME"),
    "zed": HostProfile(".agents", ".agents", "Zed 通用 Agent Skills", agent_format=""),
    "kimi-code": HostProfile(".kimi-code", ".kimi-code", "Kimi Code CLI 技能", "KIMI_CODE_HOME", agent_format=""),
    "zcode": HostProfile(".zcode", ".zcode", "ZCode 技能", agent_format=""),
    "trae-global": HostProfile(".trae", ".trae", "TRAE 国际版技能", agent_format=""),
    "windsurf": HostProfile(".codeium/windsurf", ".windsurf", "Windsurf Editor 技能", agent_format=""),
    "qoderwork": HostProfile(".qoderwork", None, "QoderWork 中外版共用技能", agent_format=""),
    "comate": HostProfile(".comate", ".comate", "Comate IDE 技能", agent_format=""),
    "vscode": HostProfile(".copilot", ".github", "VS Code Copilot 技能", agent_format=""),
}
HOSTS = ("all", "skills", "expert", "codex", "codex-expert", "trae", "antigravity", *PORTABLE_HOSTS)

# 应用运行时标记，不是包内容；参与比对会制造假漂移。
# .in_use/<pid> 占用标记；.orphaned_at 是宿主未认领包时写的时间戳。
SKIP_DIRS = frozenset({"__pycache__", ".in_use"})
SKIP_FILES = frozenset({".orphaned_at"})
SKIP_SUFFIXES = frozenset({".pyc", ".pyo"})


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _replace_bytes(path: Path, content: bytes) -> None:
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        staged = Path(stream.name)
        stream.write(content)
    try:
        staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)


def _ignored(path: Path) -> bool:
    """是否属于运行时产物（目录名、文件名或后缀）。"""
    return (
        bool(set(path.parts) & SKIP_DIRS)
        or path.name in SKIP_FILES
        or path.suffix in SKIP_SUFFIXES
    )


def _skill_plan(pkg: str) -> dict[str, Path]:
    """一个技能包的「应有文件」映射：相对路径 → 源文件。

    注入的 ``references/cw-gates.md`` 也在计划内——它不是包内副本，而是安装期
    从 ``kernel/`` 拷入的投影，故必须参与漂移比对（否则门禁改了不报）。
    """
    src = SKILLS_ROOT / pkg
    plan: dict[str, Path] = {"SKILL.md": src / "SKILL.md"}
    for extra in EXTRA_FILES:
        if (src / extra).is_file():
            plan[extra] = src / extra
    for name in ASSET_DIRS:
        base = src / name
        if not base.is_dir():
            continue
        for item in sorted(base.rglob("*")):
            if item.is_file() and not _ignored(item.relative_to(base)):
                plan[f"{name}/{item.relative_to(base).as_posix()}"] = item
    plan[f"references/{GATES_NAME}"] = GATES
    if pkg == TEAM_PACKAGE:
        plan.update(_team_injections())
    return plan


def _team_injections() -> dict[str, Path]:
    """团队技能包的安装期投影：角色文件与派工规程，源在 ``experts/``。

    返回空字典表示源缺失；调用方（``main``）已先做 fail-closed 前置检查，
    不会把缺角色的包静默铺到宿主。
    """
    if not EXPERT_ROOT.is_dir():
        return {}
    plan = {
        f"references/{item.name}": item
        for item in sorted((EXPERT_ROOT / "agents").glob("*.md"))
        if item.is_file()
    }
    protocol = EXPERT_ROOT / "docs" / "dispatch-protocol.md"
    if protocol.is_file():
        plan["references/dispatch-protocol.md"] = protocol
    return plan


def _expert_plan() -> dict[str, Path]:
    """专家团的「应有文件」映射。"""
    if not EXPERT_ROOT.is_dir():
        return {}
    return {
        item.relative_to(EXPERT_ROOT).as_posix(): item
        for item in sorted(EXPERT_ROOT.rglob("*"))
        if item.is_file() and not _ignored(item.relative_to(EXPERT_ROOT))
    }


def expert_version() -> str:
    """从 plugin.json 读版本号；读不到返回空串（缓存目录名依赖它）。"""
    try:
        data = json.loads((EXPERT_ROOT / EXPERT_PLUGIN).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return ""
    return str(data.get("version") or "")


def _marketplace_entry() -> dict[str, str]:
    """从 plugin.json 生成 marketplace.json 的注册条目（单一源）。"""
    data = json.loads((EXPERT_ROOT / EXPERT_PLUGIN).read_text(encoding="utf-8-sig"))
    return {
        "name": EXPERT_NAME,
        "source": f"./plugins/{EXPERT_NAME}",
        "description": str(data.get("description") or ""),
        "version": str(data.get("version") or ""),
    }


def _marketplace_skeleton() -> dict:
    return {
        "name": WB_MARKETPLACE.name,
        "description": f"{WB_MARKETPLACE.name} marketplace (auto-generated)",
        "plugins": [],
    }


def _read_marketplace() -> dict:
    """读现有注册表；不存在或格式损坏时返回空骨架。"""
    if not MARKET_MANIFEST.is_file():
        return _marketplace_skeleton()
    try:
        data = json.loads(MARKET_MANIFEST.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return _marketplace_skeleton()
    if not isinstance(data, dict):
        return _marketplace_skeleton()
    if not isinstance(data.get("plugins"), list):
        data["plugins"] = []
    return data


def marketplace_diff() -> list[str]:
    """专家是否已注册到 marketplace.json（专家中心可见性的前置条件）。

    只投影文件不写注册表时，WorkBuddy 专家中心看不到包——这正是 ``--check``
    此前报 OK 却界面空白的根因，必须纳入一致性校验。
    """
    problems: list[str] = []
    if not MARKET_MANIFEST.is_file():
        return [f"缺失注册表 {MARKET_MANIFEST}（专家中心不可见）"]
    data = _read_marketplace()
    entry = _marketplace_entry()
    match = [p for p in data["plugins"] if isinstance(p, dict) and p.get("name") == EXPERT_NAME]
    if not match:
        return [f"注册表未登记 {EXPERT_NAME}（专家中心不可见）"]
    actual = match[0]
    for key, expected in entry.items():
        if actual.get(key) != expected:
            problems.append(f"注册表 {key} 不符（期望 {expected!r}）")
    return problems


def marketplace_apply() -> int:
    """幂等登记专家：保留他人条目，只 upsert 本包；原子写入。返回条目数。"""
    data = _read_marketplace()
    entry = _marketplace_entry()
    replaced = False
    for i, plugin in enumerate(data["plugins"]):
        if isinstance(plugin, dict) and plugin.get("name") == EXPERT_NAME:
            data["plugins"][i] = entry
            replaced = True
            break
    if not replaced:
        data["plugins"].append(entry)
    data.setdefault("name", WB_MARKETPLACE.name)
    if not data.get("description"):
        data["description"] = f"{WB_MARKETPLACE.name} marketplace (auto-generated)"

    MARKET_MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    with tempfile.NamedTemporaryFile(
        dir=MARKET_MANIFEST.parent, delete=False, mode="w", encoding="utf-8"
    ) as stream:
        staged = Path(stream.name)
        stream.write(payload)
    try:
        staged.replace(MARKET_MANIFEST)
    finally:
        staged.unlink(missing_ok=True)
    return len(data["plugins"])


def marketplace_uninstall() -> int:
    """移除本包登记，保留其他条目和用户注册表元数据。"""
    if not MARKET_MANIFEST.is_file():
        return 0
    data = _read_marketplace()
    kept = [
        p for p in data["plugins"]
        if not (isinstance(p, dict) and p.get("name") == EXPERT_NAME)
    ]
    if len(kept) == len(data["plugins"]):
        return len(kept)
    data["plugins"] = kept
    if data == _marketplace_skeleton():
        MARKET_MANIFEST.unlink()
        return 0
    payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    with tempfile.NamedTemporaryFile(
        dir=MARKET_MANIFEST.parent, delete=False, mode="w", encoding="utf-8"
    ) as stream:
        staged = Path(stream.name)
        stream.write(payload)
    try:
        staged.replace(MARKET_MANIFEST)
    finally:
        staged.unlink(missing_ok=True)
    return len(kept)


def active_workbuddy_uid() -> str | None:
    """当前登录账号 uid；宿主未登录或未安装时返回 None。

    ``~/.workbuddy/experts/custom/`` 下有多个 uid 目录，靠目录名猜测会装错账号。
    宿主自己在 ``storage/skeleton/account-snapshot.json`` 写 primary.uid，这才是权威源。
    取不到时跳过本落点（与 Trae 未安装同理）：CI 没有 WorkBuddy 时不应制造假红。
    """
    try:
        data = json.loads(WB_ACCOUNT_SNAPSHOT.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    primary = data.get("primary") if isinstance(data, dict) else None
    uid = primary.get("uid") if isinstance(primary, dict) else None
    return uid if isinstance(uid, str) and uid else None


def install_list_path(uid: str) -> Path:
    """当前账号的「已安装专家」清单路径。"""
    return WB_EXPERTS_ROOT / uid / "experts.json"


def _read_install_list(path: Path) -> list[str]:
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, list) or any(not isinstance(item, str) for item in data):
        raise ValueError(f"已安装专家清单格式异常（应为字符串数组）：{path}")
    return data


def _write_install_list(path: Path, entries: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    _replace_bytes(path, (json.dumps(entries, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def install_list_diff(uid: str) -> list[str]:
    """当前账号是否已把本包登记为「已安装」（专家中心显示的前置条件）。"""
    path = install_list_path(uid)
    if not path.is_file():
        return [f"账号 {uid} 未安装 {EXPERT_NAME}（清单缺失：{path}）"]
    entries = _read_install_list(path)
    if EXPERT_NAME not in entries:
        return [f"账号 {uid} 的已安装清单缺少 {EXPERT_NAME}（专家中心不可见）"]
    return []


def install_list_apply(uid: str) -> int:
    """幂等把本包加入当前账号清单，保留其他条目和 uid 目录。返回条目数。"""
    path = install_list_path(uid)
    entries = _read_install_list(path)
    if EXPERT_NAME not in entries:
        entries.append(EXPERT_NAME)
        _write_install_list(path, entries)
    return len(entries)


def install_list_uninstall(uid: str) -> int:
    """只从当前账号清单移除本包，其他账号和其他专家条目不动。返回剩余条目数。"""
    path = install_list_path(uid)
    if not path.is_file():
        return 0
    entries = _read_install_list(path)
    kept = [item for item in entries if item != EXPERT_NAME]
    if len(kept) != len(entries):
        _write_install_list(path, kept)
    return len(kept)


def codex_expert_plan(codex_home: Path) -> dict[Path, bytes]:
    """用 WorkBuddy 共用的角色文件生成 Codex 原生注册和可读取的副本。"""
    skill = codex_home / "skills" / EXPERT_NAME
    bundle = skill / "references" / "role-pack"
    sources = _expert_plan()
    shared = {
        rel: src for rel, src in sources.items()
        if rel == "README.md" or rel.startswith(("agents/", "docs/"))
    }
    protocol = "docs/dispatch-protocol.md"
    if protocol not in shared:
        raise ValueError(f"专家团缺少 {protocol}")
    plan = {bundle / rel: src.read_bytes() for rel, src in shared.items()}
    for role in EXPERT_ROLES:
        name = f"{EXPERT_NAME}-{role}"
        rel = f"agents/{name}.md"
        if rel not in shared:
            raise ValueError(f"专家团缺少 {rel}")
        description = _role_description(name, shared[rel])
        instructions = (
            f"你是原生子代理 {name}。开工须读取同一角色包中的下列原件并按其职责执行。\n"
            f"角色文件：{(bundle / rel).as_posix()}\n"
            f"共享派工与交接规程：{(bundle / protocol).as_posix()}\n"
            "将上级给出的任务、目标仓库和读写范围视为本轮边界。"
            "Codex 子代理身份不等同于 CallWarden 注册身份。"
            "模拟和只读任务只做获准的工作，治理动作以独立授权和权威回执为准。"
        )
        values = {"name": name, "description": description, "developer_instructions": instructions}
        toml = "\n".join(f"{key} = {json.dumps(value, ensure_ascii=False)}" for key, value in values.items())
        plan[codex_home / "agents" / f"{name}.toml"] = CODEX_AGENT_MARKER + (toml + "\n").encode("utf-8")
    entry = CODEX_EXPERT_SKILL.read_bytes()
    if CODEX_SKILL_MARKER not in entry:
        raise ValueError(f"原生入口缺少安装标记：{CODEX_EXPERT_SKILL}")
    plan[skill / "SKILL.md"] = entry
    return plan


def _role_description(name: str, source: Path) -> str:
    frontmatter = source.read_text(encoding="utf-8-sig").split("---\n", 2)
    if len(frontmatter) != 3 or frontmatter[0]:
        raise ValueError(f"无效的专家角色 frontmatter：{source}")
    fields = dict(line.split(":", 1) for line in frontmatter[1].splitlines()
                  if line.startswith(("name:", "description:")))
    if fields.get("name", "").strip() != name or not fields.get("description", "").strip():
        raise ValueError(f"专家角色 name/description 缺失或与注册 ID 不符：{source}")
    return fields["description"].strip()


def sync_codex_expert(codex_home: Path, write: bool) -> tuple[int, list[str]]:
    plan = codex_expert_plan(codex_home)
    entry = codex_home / "skills" / EXPERT_NAME / "SKILL.md"
    if write and entry.is_file() and CODEX_SKILL_MARKER not in entry.read_bytes():
        raise ValueError(f"保留已有自定义技能：{entry}")
    pending = {}
    problems = []
    for dest, expected in plan.items():
        old = dest.read_bytes() if dest.is_file() else None
        if old == expected:
            continue
        if write and old is not None and dest.parent == codex_home / "agents":
            if not _managed_codex_agent(old):
                raise ValueError(f"保留已有自定义代理：{dest}")
        pending[dest] = expected
        reason = "缺失" if old is None else "内容不同"
        problems.append(f"{reason} {dest.relative_to(codex_home).as_posix()}")
    if write:
        for dest, data in pending.items():
            dest.parent.mkdir(parents=True, exist_ok=True)
            _replace_bytes(dest, data)
    return len(plan), problems


def _managed_codex_agent(content: bytes) -> bool:
    return content.split(b"\n", 1)[0].rstrip(b"\r") == CODEX_AGENT_MARKER.rstrip(b"\n")


def _codex_expert_removal(codex_home: Path) -> tuple[list[Path], Path | None]:
    """返回带安装标记的文件及其托管角色包。"""
    agents = []
    for role in EXPERT_ROLES:
        path = codex_home / "agents" / f"{EXPERT_NAME}-{role}.toml"
        if path.is_file() and _managed_codex_agent(path.read_bytes()):
            agents.append(path)
    skill = codex_home / "skills" / EXPERT_NAME
    entry = skill / "SKILL.md"
    bundle = skill / "references" / "role-pack"
    if entry.is_file() and CODEX_SKILL_MARKER in entry.read_bytes():
        return [entry, *agents], bundle
    if not entry.exists() and agents:
        # 入口文件缺失时，仍由原生代理的安装标记识别残留的托管角色包。
        return agents, bundle
    return agents, None


def _portable_roots(host: str, project: Path | None, removing: bool = False) -> dict[str, Path]:
    roots = {}
    for name, profile in PORTABLE_HOSTS.items():
        if host not in ("all", name):
            continue
        override = os.environ.get(profile.config_env) if profile.config_env else None
        user_root = Path(override).expanduser() if override else Path.home() / profile.user_dir
        root = project / profile.project_dir if project is not None and profile.project_dir else user_root
        markers = ("argv.json", "settings.json", "config.json", "config.toml", "opencode.json")
        managed_entry = root / "skills" / TEAM_PACKAGE / "SKILL.md"
        if host == name or removing or any((root / marker).is_file() for marker in markers) or (
            managed_entry.is_file() and PORTABLE_MARKER in managed_entry.read_bytes()
        ):
            resolved = root.resolve()
            if project is not None and not resolved.is_relative_to(project):
                raise ValueError(f"宿主目录在指定项目之外：{root}")
            roots[name] = resolved
    if len(set(roots.values())) != len(roots):
        raise ValueError("多个宿主使用同一个配置目录，请分别指定宿主")
    return roots


def _portable_agent_paths(profile: HostProfile, root: Path) -> dict[str, Path]:
    if not profile.agent_format:
        return {}
    suffix = ".json" if profile.agent_format == "kiro" else ".md"
    names = (f"{EXPERT_NAME}-{role}" for role in EXPERT_ROLES)
    return {name: root / "agents" / f"{name}{suffix}" for name in names}


def _portable_plan(profile: HostProfile, root: Path, project: Path | None) -> dict[Path, bytes]:
    plan = {}
    for package in SKILL_PACKAGES:
        for rel, src in _skill_plan(package).items():
            body = src.read_bytes()
            if rel == "SKILL.md":
                body += b"\n" + PORTABLE_MARKER + b"\n"
            plan[root / "skills" / package / rel] = body
    visible_root = root.relative_to(project) if project is not None else root
    references = visible_root / "skills" / TEAM_PACKAGE / "references"
    if root / "skills" / TEAM_PACKAGE / "references" / "dispatch-protocol.md" not in plan:
        raise ValueError("专家团缺少 dispatch-protocol.md")
    for name, dest in _portable_agent_paths(profile, root).items():
        role = f"{name}.md"
        if root / "skills" / TEAM_PACKAGE / "references" / role not in plan:
            raise ValueError(f"专家团缺少 {role}")
        description = _role_description(name, EXPERT_ROOT / "agents" / role)
        instructions = (
            f"{PORTABLE_MARKER.decode()}\n"
            f"开工读取角色原件 `{(references / role).as_posix()}` 和共享规程 "
            f"`{(references / 'dispatch-protocol.md').as_posix()}`，按其中的职责和获准范围执行。\n"
        )
        if profile.agent_format == "kiro":
            resources = [f"file://{(references / item).as_posix()}" for item in (role, "dispatch-protocol.md")]
            resources.extend(f"skill://{(visible_root / 'skills' / pkg / 'SKILL.md').as_posix()}"
                             for pkg in SKILL_PACKAGES)
            # Kiro 对未声明 tools 的 agent 不授予任何读写/shell 工具，必须显式声明。
            # 不要写 allowedTools：实测带 allowedTools 的 agent 会被工作流注册表跳过（not registered）。
            profile_data = {
                "name": name,
                "description": description,
                "prompt": instructions,
                "tools": ["read", "write", "shell"],
                "resources": resources,
            }
            body = json.dumps(profile_data, ensure_ascii=False, indent=2) + "\n"
        else:
            role_field = "mode: subagent" if profile.agent_format == "opencode" else f"name: {name}"
            body = f"---\n{role_field}\ndescription: {json.dumps(description, ensure_ascii=False)}\n---\n\n{instructions}"
        plan[dest] = body.encode("utf-8")
    return plan


def _portable_sync_plan(
    profile: HostProfile, root: Path, project: Path | None, writing: bool
) -> tuple[int, list[str], dict[Path, bytes]]:
    plan = _portable_plan(profile, root, project)
    pending = {}
    problems = []
    for dest, expected in plan.items():
        if writing and not dest.resolve().is_relative_to(root):
            raise ValueError(f"安装目标在宿主目录之外：{dest}")
        if writing and dest.exists() and not dest.is_file():
            raise ValueError(f"安装目标应为文件：{dest}")
        old = dest.read_bytes() if dest.is_file() else None
        if old == expected:
            continue
        if writing and dest.exists():
            entry = (root / "skills" / dest.relative_to(root).parts[1] / "SKILL.md"
                     if dest.is_relative_to(root / "skills") else dest)
            legacy_skill = dest == entry and old == expected.removesuffix(b"\n" + PORTABLE_MARKER + b"\n")
            if not legacy_skill and (not entry.is_file() or PORTABLE_MARKER not in entry.read_bytes()):
                raise ValueError(f"保留已有自定义文件：{dest}")
        problems.append(f"{'缺失' if old is None else '内容不同'} {dest.relative_to(root).as_posix()}")
        pending[dest] = expected
    return len(plan), problems, pending


def _portable_removal(profile: HostProfile, root: Path) -> list[Path]:
    files = [
        path for path in _portable_agent_paths(profile, root).values()
        if path.is_file() and PORTABLE_MARKER in path.read_bytes()
    ]
    for pkg in SKILL_PACKAGES:
        package = root / "skills" / pkg
        entry = package / "SKILL.md"
        if entry.is_file() and PORTABLE_MARKER in entry.read_bytes():
            files.extend(package / rel for rel in _skill_plan(pkg)
                         if rel != "SKILL.md" and (package / rel).is_file())
            files.append(entry)
    for path in files:
        if not path.resolve().is_relative_to(root):
            raise ValueError(f"卸载目标在宿主目录之外：{path}")
    return files


def _host_consumed_settings(
    label: str, problems: list[str], plan: dict[str, Path]
) -> list[str]:
    """放行宿主认领 Team 专家团时对 market 落点 settings.json 的消费。

    宿主装载 Team 型专家团时会读走 market 包里的 `settings.json`（内容即主理人
    绑定 `{"agent": "<team>-team-lead"}`）来确定用谁当主理人，这是成功认领的
    标志，不是丢文件。但放行有严格前提：实际加载的 cache 副本必须存在且逐字节
    等于仓内源——否则仍是真的缺失/篡改，照常报漂移。
    """
    if label != f"workbuddy-market/{EXPERT_NAME}" or "缺失 settings.json" not in problems:
        return problems
    version = expert_version()
    if not version:
        return problems
    expected = plan.get("settings.json")
    cached = WB_CACHE / EXPERT_NAME / version / "settings.json"
    if expected and cached.is_file() and sha256(cached) == sha256(expected):
        return [p for p in problems if p != "缺失 settings.json"]
    return problems


def diff(plan: dict[str, Path], dest: Path) -> list[str]:
    """比对计划与落点，返回差异描述（空列表 = 一致）。"""
    problems: list[str] = []
    existing = (
        {
            item.relative_to(dest).as_posix()
            for item in dest.rglob("*")
            if item.is_file() and not _ignored(item.relative_to(dest))
        }
        if dest.is_dir()
        else set()
    )
    for rel, src in sorted(plan.items()):
        target = dest / rel
        if not target.is_file():
            problems.append(f"缺失 {rel}")
        elif sha256(target) != sha256(src):
            problems.append(f"内容不同 {rel}")
    for rel in sorted(existing - set(plan)):
        problems.append(f"多余 {rel}")
    return problems


def apply(plan: dict[str, Path], dest: Path) -> int:
    """把计划写入落点，删掉计划外文件；返回写入文件数。

    不做「先 rmtree 再铺」：专家团的 cache 目录里有应用运行时写的 ``.in_use``，
    整目录删除会把正在使用的会话踢掉。
    """
    dest.mkdir(parents=True, exist_ok=True)
    for item in list(dest.rglob("*")):
        if item.is_file() and not _ignored(item.relative_to(dest)):
            if item.relative_to(dest).as_posix() not in plan:
                item.unlink()
    for rel, src in sorted(plan.items()):
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)
    return len(plan)


def snippet_text(pkg: str) -> str:
    """读一个 AGENTS.md 注入段的单一源；marker 必须成对且包住整段。

    正文里不再有 PowerShell 的双反引号转义——那是为了喂 here-string 才存在的，
    存成普通 Markdown 后由 install.ps1 与 mount.py 各自原样使用。
    """
    path = SNIPPETS / f"agents-md-snippet-{pkg}.md"
    if not path.is_file():
        raise OSError(f"找不到注入单一源：{path}")
    text = path.read_text(encoding="utf-8-sig").rstrip("\r\n")
    begin, end = f"<!-- {pkg}:begin -->", f"<!-- {pkg}:end -->"
    if not (text.startswith(begin) and text.endswith(end)):
        raise ValueError(f"注入源 marker 不完整（须 begin 开头 / end 结尾）：{path}")
    return text


def _read_text_any(path: Path) -> str:
    """兼容历史编码：现有 Codex AGENTS.md 由 PowerShell 默认编码写成 GBK。

    读回来后统一以 UTF-8 写回，之后 install.ps1 与 mount.py 都显式指定 UTF8，
    不再依赖宿主默认编码——静默用错编码会把中文指令写成乱码。
    """
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise OSError(f"无法解码 {path}（已试 utf-8 / gbk）")


def agents_diff(dest: Path = CODEX_AGENTS) -> list[str]:
    """比对 Codex AGENTS.md 的三个注入段与仓内单一源。"""
    problems: list[str] = []
    content = _read_text_any(dest) if dest.is_file() else ""
    for pkg in PACKAGES:
        section = snippet_text(pkg)
        begin, end = f"<!-- {pkg}:begin -->", f"<!-- {pkg}:end -->"
        start = content.find(begin)
        stop = content.find(end, start + 1) if start >= 0 else -1
        if start < 0:
            problems.append(f"缺失注入段 {pkg}")
        elif stop < 0:
            problems.append(f"注入段未闭合 {pkg}")
        elif content[start : stop + len(end)] != section:
            problems.append(f"注入段内容不同 {pkg}")
    return problems


def agents_apply(dest: Path = CODEX_AGENTS) -> int:
    """幂等写入三个注入段；marker 之外的用户内容原样保留。返回写入段数。"""
    content = _read_text_any(dest) if dest.is_file() else ""
    for pkg in PACKAGES:
        section = snippet_text(pkg)
        begin, end = f"<!-- {pkg}:begin -->", f"<!-- {pkg}:end -->"
        start = content.find(begin)
        stop = content.find(end, start + 1) if start >= 0 else -1
        if start >= 0 and stop >= 0:
            content = content[:start] + section + content[stop + len(end) :]
        else:
            content = content.rstrip() + "\n\n" + section + "\n"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(content, encoding="utf-8")
    return len(PACKAGES)


def _agents_removal(dest: Path) -> tuple[bytes, int]:
    """按成对标记移除注入段，原样保留其余字节。"""
    if not dest.is_file():
        return b"", 0
    content = dest.read_bytes()
    bom = b"\xef\xbb\xbf" if content.startswith(b"\xef\xbb\xbf") else b""
    body = content[len(bom):]
    names = b"|".join(pkg.encode("ascii") for pkg in PACKAGES)
    tags = re.compile(
        rb"^[ \t]*<!-- (" + names + rb"):(begin|end) -->[ \t]*(?:\r?\n|$)",
        re.MULTILINE,
    )
    kept = [bom]
    start = None
    cursor = 0
    removed = 0
    for tag in tags.finditer(body):
        if start is None and tag[2] == b"begin":
            start = tag
        elif start is not None and tag[2] == b"end" and tag[1] == start[1]:
            kept.append(body[cursor:start.start()])
            cursor = tag.end()
            removed += 1
            start = None
        else:
            raise ValueError(f"AGENTS.md 注入段标记不成对：{dest}")
    if start is not None:
        raise ValueError(f"AGENTS.md 注入段未闭合：{dest}")
    kept.append(body[cursor:])
    return b"".join(kept), removed


def _antigravity_plan() -> dict[str, Path]:
    """Antigravity 插件投影计划：plugin.json + agents/ + rules/ + skills/。"""
    plan: dict[str, Path] = {}
    plugin_src = REPO_ROOT / "tools" / "antigravity" / "plugin.json"
    if plugin_src.is_file():
        plan["plugin.json"] = plugin_src
    agents_dir = EXPERT_ROOT / "agents"
    if agents_dir.is_dir():
        for p in sorted(agents_dir.glob("*.md")):
            plan[f"agents/{p.name}"] = p
    if GATES.is_file():
        plan["rules/AGENTS.md"] = GATES
    for pkg in SKILL_PACKAGES:
        for rel, src in _skill_plan(pkg).items():
            plan[f"skills/{pkg}/{rel}"] = src
    return plan


def targets(host: str) -> list[tuple[str, Path, dict[str, Path]]]:
    """组装 (标签, 落点, 计划) 三元组。host 取 all/skills/expert/codex/codex-expert/trae。"""
    out: list[tuple[str, Path, dict[str, Path]]] = []
    if host in ("all", "skills"):
        for pkg in SKILL_PACKAGES:
            out.append((f"workbuddy-skills/{pkg}", WB_SKILLS / pkg, _skill_plan(pkg)))
    if host == "trae" or (host == "all" and trae_installed()):
        for pkg in SKILL_PACKAGES:
            out.append((f"trae-skills/{pkg}", TRAE_SKILLS / pkg, _skill_plan(pkg)))
    if host == "antigravity" or (host == "all" and antigravity_installed()):
        out.append((f"antigravity/{EXPERT_NAME}", AGY_EXPERT_DIR, _antigravity_plan()))
    if host in ("all", "expert"):
        version = expert_version()
        plan = _expert_plan()
        out.append((f"workbuddy-market/{EXPERT_NAME}", WB_MARKET / EXPERT_NAME, plan))
        if version:
            # 实际加载的是 cache 副本；只写 marketplaces 不生效（已实测）。
            out.append((f"workbuddy-cache/{EXPERT_NAME}@{version}", WB_CACHE / EXPERT_NAME / version, plan))
    return out


def uninstall(host: str, json_output: bool, project: Path | None = None) -> int:
    """清理选定目标。先校验占用、标记和路径，再写入。"""
    selected = set(HOSTS[1:]) if host == "all" else {host}
    expert_dirs = (WB_MARKET / EXPERT_NAME, WB_CACHE / EXPERT_NAME) if "expert" in selected else ()
    directories = list(expert_dirs)
    if "skills" in selected:
        directories.extend(WB_SKILLS / pkg for pkg in SKILL_PACKAGES)
    if "trae" in selected:
        directories.extend(TRAE_SKILLS / pkg for pkg in SKILL_PACKAGES)
    if "antigravity" in selected:
        directories.append(AGY_EXPERT_DIR)

    removed = []
    sections = 0
    remaining = None
    install_remaining = None
    try:
        portable_files = []
        portable_parents = set()
        for name, root in _portable_roots(host, project, removing=True).items():
            managed_files = _portable_removal(PORTABLE_HOSTS[name], root)
            portable_files.extend(managed_files)
            portable_parents.update(parent for file in managed_files for parent in file.parents
                                    if root in parent.parents)
        for dest in expert_dirs:
            for marker in dest.rglob(".in_use"):
                if marker.is_file() or (marker.is_dir() and any(marker.iterdir())):
                    raise ValueError(f"专家包仍被 WorkBuddy 占用：{marker}")
        if "codex" in selected:
            retained, sections = _agents_removal(CODEX_AGENTS)
        native_files, bundle = _codex_expert_removal(CODEX_HOME) if "codex-expert" in selected else ([], None)
        if bundle is not None:
            directories.append(bundle)
        for dest in directories:
            if dest.exists() and dest.resolve() != dest.parent.resolve() / dest.name:
                raise ValueError(f"卸载目标指向另一目录：{dest}")

        if sections:
            _replace_bytes(CODEX_AGENTS.resolve(), retained)
        for dest in directories:
            if dest.is_dir():
                shutil.rmtree(dest)
                removed.append(str(dest))
        for path in (*native_files, *portable_files):
            path.unlink()
            removed.append(str(path))
        for parent in sorted(portable_parents, key=lambda path: (-len(path.parts), path)):
            if parent.is_dir() and parent.resolve() == parent and not any(parent.iterdir()):
                parent.rmdir()
        if bundle is not None:
            for parent in (bundle.parent, bundle.parent.parent):
                if parent.is_dir() and not parent.is_symlink() and not any(parent.iterdir()):
                    parent.rmdir()
        if expert_dirs:
            remaining = marketplace_uninstall()
            uid = active_workbuddy_uid()
            if uid:
                install_remaining = install_list_uninstall(uid)
    except (OSError, ValueError) as exc:
        print(f"失败：{exc}", file=sys.stderr)
        return EXIT_VIOLATION

    if json_output:
        payload = {"ok": True, "host": host, "removed": removed, "removed_sections": sections}
        if remaining is not None:
            payload["registry_plugins"] = remaining
        if install_remaining is not None:
            payload["installed_experts"] = install_remaining
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"UNINSTALL {host}：清理 {len(removed)} 个落点，移除 {sections} 段 AGENTS.md 注入")
        if remaining is not None:
            print(f"  注册表剩余 {remaining} 个条目")
        if install_remaining is not None:
            print(f"  当前账号已安装专家剩余 {install_remaining} 个")
        for path in removed:
            print(f"  removed {path}")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    help_aliases = {"?", "-?", "--?", "/?", "-h", "--h", "/h", "h",
                    "help", "-help", "--help", "/help"}
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    if len(raw_argv) == 1 and raw_argv[0].lower() in help_aliases:
        argv = ["--help"]
    else:
        argv = ["--help" if item.lower() in help_aliases else item for item in raw_argv]
    parser = argparse.ArgumentParser(
        description="挂载跨宿主技能包与专家团，并检查漂移",
        formatter_class=argparse.RawTextHelpFormatter,
    )
    parser.add_argument("--check", action="store_true", help="只比对不落盘（默认行为）")
    parser.add_argument("--apply", action="store_true", help="写入落点")
    parser.add_argument(
        "--uninstall", action="store_true", help="卸载选中的目标（与安装及检查模式互斥）"
    )
    parser.add_argument(
        "--host",
        default="all",
        choices=HOSTS,
        metavar="TARGET",
        help=(
            "选择挂载目标\n"
            "  all           全部目标（默认）\n"
            "  skills        WorkBuddy 技能（~/.workbuddy/skills）\n"
            "  expert        WorkBuddy 专家团（~/.workbuddy/plugins）\n"
            "  codex         Codex 的 AGENTS.md 注入段\n"
            "  codex-expert  Codex 原生代理与调用技能\n"
            "  trae          Trae CN 技能目录\n"
            "  antigravity   Antigravity 插件（~/.gemini/config/plugins）\n"
            + "\n".join(f"  {name:<13} {profile.label}" for name, profile in PORTABLE_HOSTS.items())
        ),
    )
    parser.add_argument(
        "--check-source",
        action="store_true",
        help="只校验仓内源可合成（不依赖宿主落点，CI 用）",
    )
    parser.add_argument("--json", action="store_true", help="输出 JSON（CI 解析用）")
    parser.add_argument("--project", type=Path, help="为指定的项目安装或清理可移植宿主包")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:  # --help → 0；用法错 → argparse 抛 2，统一转 64
        return EXIT_OK if not exc.code else EXIT_USAGE

    if (args.apply or args.uninstall) and (args.check or args.check_source):
        print("失败：--check/--check-source 与 --apply/--uninstall 互斥", file=sys.stderr)
        return EXIT_USAGE
    if args.apply and args.uninstall:
        print("失败：--apply 与 --uninstall 互斥", file=sys.stderr)
        return EXIT_USAGE

    project = args.project.resolve() if args.project is not None else None
    if project is not None and (args.host not in PORTABLE_HOSTS or not PORTABLE_HOSTS[args.host].project_dir
                                or not project.is_dir()):
        print("失败：--project 需要已存在的项目目录及单个支持项目范围的宿主", file=sys.stderr)
        return EXIT_USAGE
    if args.uninstall:
        return uninstall(args.host, args.json, project)

    if not GATES.is_file():
        print(f"失败：找不到门禁唯一源 {GATES}", file=sys.stderr)
        return EXIT_VIOLATION
    if not SKILLS_ROOT.is_dir():
        print(f"失败：找不到技能根 {SKILLS_ROOT}", file=sys.stderr)
        return EXIT_VIOLATION
    if args.host != "codex" and not EXPERT_ROOT.is_dir():
        # 团队技能包的角色文件从这里注入；缺源时必须 fail-closed，不能铺出缺角色的包。
        print(f"失败：找不到专家团 {EXPERT_ROOT}", file=sys.stderr)
        return EXIT_VIOLATION
    if args.host in ("all", "codex") and not SNIPPETS.is_dir():
        print(f"失败：找不到 AGENTS.md 注入单一源 {SNIPPETS}", file=sys.stderr)
        return EXIT_VIOLATION

    if args.check_source:
        # CI 上没有 ~/.workbuddy 落点，--check 会全报缺失；这里只验证「仓内源能合成出
        # 完整包」，覆盖门禁文件、技能包与专家团声明的完整性，不产生假红。
        try:
            plans = {pkg: _skill_plan(pkg) for pkg in SKILL_PACKAGES}
            plans[f"experts/{EXPERT_NAME}"] = _expert_plan()
            codex_files = len(codex_expert_plan(CODEX_HOME))
            portable_counts = {
                name: len(_portable_plan(profile, REPO_ROOT / (profile.project_dir or profile.user_dir), REPO_ROOT))
                for name, profile in PORTABLE_HOSTS.items()
            }
        except (OSError, ValueError) as exc:
            print(f"失败：{exc}", file=sys.stderr)
            return EXIT_VIOLATION
        for name, plan in plans.items():
            missing = [rel for rel, src in plan.items() if not src.is_file()]
            if missing:
                print(f"失败：{name} 源文件不存在：{', '.join(missing)}", file=sys.stderr)
                return EXIT_VIOLATION
            print(f"SOURCE OK {name:<24} files={len(plan)}")
        print(f"SOURCE OK {'codex-expert':<24} files={codex_files}")
        for name, count in portable_counts.items():
            print(f"SOURCE OK {name:<24} files={count}")
        return EXIT_OK

    results = []
    drifted = 0
    try:
        portable = {
            name: (root, *_portable_sync_plan(PORTABLE_HOSTS[name], root, project, args.apply))
            for name, root in _portable_roots(args.host, project).items()
        }
    except (OSError, ValueError) as exc:
        print(f"失败：{exc}", file=sys.stderr)
        return EXIT_VIOLATION
    if args.host in ("all", "codex"):
        try:
            problems = agents_diff(CODEX_AGENTS)
        except (OSError, ValueError) as exc:
            print(f"失败：{exc}", file=sys.stderr)
            return EXIT_VIOLATION
        drifted += bool(problems)
        results.append(
            {
                "target": "codex/AGENTS.md",
                "path": str(CODEX_AGENTS),
                "files": len(PACKAGES),
                "ok": not problems,
                "problems": problems,
            }
        )
        if args.apply:
            written = agents_apply(CODEX_AGENTS)
            print(f"APPLY {'codex/AGENTS.md':<46} sections={written}")

    if args.host in ("all", "codex-expert"):
        try:
            count, problems = sync_codex_expert(CODEX_HOME, args.apply)
        except (OSError, ValueError) as exc:
            print(f"失败：{exc}", file=sys.stderr)
            return EXIT_VIOLATION
        drifted += bool(problems)
        results.append({"target": "codex-expert", "path": str(CODEX_HOME),
                        "files": count, "ok": not problems, "problems": problems})
        if args.apply:
            print(f"APPLY {'codex-expert':<46} files={count}")

    for name, (root, count, problems, pending) in portable.items():
        drifted += bool(problems)
        results.append({"target": name, "path": str(root), "files": count,
                        "ok": not problems, "problems": problems})
        if args.apply:
            try:
                for dest, data in pending.items():
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    _replace_bytes(dest, data)
            except OSError as exc:
                print(f"失败：{exc}", file=sys.stderr)
                return EXIT_VIOLATION
            print(f"APPLY {name:<46} files={count}")

    for label, dest, plan in targets(args.host):
        problems = _host_consumed_settings(label, diff(plan, dest), plan)
        drifted += bool(problems)
        results.append(
            {"target": label, "path": str(dest), "files": len(plan), "ok": not problems, "problems": problems}
        )
        if args.apply:
            written = apply(plan, dest)
            print(f"APPLY {label:<46} files={written}")

    # 专家团必须同时注册到 marketplace.json，否则文件投影 OK 但专家中心不可见。
    if args.host in ("all", "expert"):
        try:
            problems = marketplace_diff()
        except (OSError, ValueError) as exc:
            print(f"失败：{exc}", file=sys.stderr)
            return EXIT_VIOLATION
        drifted += bool(problems)
        results.append(
            {
                "target": "workbuddy-marketplace/registration",
                "path": str(MARKET_MANIFEST),
                "files": 1,
                "ok": not problems,
                "problems": problems,
            }
        )
        if args.apply:
            count = marketplace_apply()
            print(f"APPLY {'workbuddy-marketplace/registration':<46} plugins={count}")

    # 注册表只让专家「可发现」；专家中心是否显示还取决于当前账号的已安装清单。
    # 跨账号切换时清单不继承，所以必须随 apply/check/uninstall 一起同步，否则假绿。
    uid = active_workbuddy_uid() if args.host in ("all", "expert") else None
    if uid:
        try:
            problems = install_list_diff(uid)
        except (OSError, ValueError) as exc:
            print(f"失败：{exc}", file=sys.stderr)
            return EXIT_VIOLATION
        drifted += bool(problems)
        results.append(
            {
                "target": "workbuddy-installed-experts",
                "path": str(install_list_path(uid)),
                "files": 1,
                "ok": not problems,
                "problems": problems,
            }
        )
        if args.apply:
            count = install_list_apply(uid)
            print(f"APPLY {'workbuddy-installed-experts':<46} experts={count}")

    if args.json:
        print(json.dumps({"ok": not drifted, "targets": results}, ensure_ascii=False, indent=2))
    elif not args.apply:
        for r in results:
            print(f"{'OK   ' if r['ok'] else 'DRIFT'} {r['target']:<46} files={r['files']}")
        for r in results:
            for p in r["problems"]:
                print(f"       - {r['target']}: {p}", file=sys.stderr)

    if args.apply:
        print(f"\n挂载完成：{len(results)} 个落点（host={args.host}）")
        print("重启宿主会话后生效（技能列表按目录签名缓存，会自动重建）。")
        return EXIT_OK

    if drifted:
        print(f"\n{drifted} 个落点与仓库不一致；跑 --apply 同步。", file=sys.stderr)
        return EXIT_VIOLATION
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
