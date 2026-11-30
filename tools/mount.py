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
    python tools/mount.py --uninstall --host expert  # 卸载专家团（含注册）
    python tools/mount.py --uninstall --host trae    # 卸载 Trae 技能目录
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
import shutil
import sys
import tempfile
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


def trae_installed() -> bool:
    """Trae 是否真实安装：目录存在且有自身写入的配置文件。"""
    return TRAE_HOME.is_dir() and any((TRAE_HOME / m).is_file() for m in TRAE_MARKERS)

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

# 应用运行时标记，不是包内容；参与比对会制造假漂移。
# .in_use/<pid> 占用标记；.orphaned_at 是宿主未认领包时写的时间戳。
SKIP_DIRS = frozenset({"__pycache__", ".in_use"})
SKIP_FILES = frozenset({".orphaned_at"})
SKIP_SUFFIXES = frozenset({".pyc", ".pyo"})


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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


def _read_marketplace() -> dict:
    """读现有注册表；不存在或格式损坏时返回空骨架。"""
    skeleton = {
        "name": WB_MARKETPLACE.name,
        "description": f"{WB_MARKETPLACE.name} marketplace (auto-generated)",
        "plugins": [],
    }
    if not MARKET_MANIFEST.is_file():
        return skeleton
    try:
        data = json.loads(MARKET_MANIFEST.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return skeleton
    if not isinstance(data, dict):
        return skeleton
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
    """从注册表移除本包；幂等。返回剩余条目数。

    没有他人条目时一并删掉注册表文件，让落点回到「从未安装」的干净状态——
    这样 --uninstall 后再 --check 应报三处全缺，便于验证重装。
    """
    if not MARKET_MANIFEST.is_file():
        return 0
    data = _read_marketplace()
    kept = [
        p for p in data["plugins"]
        if not (isinstance(p, dict) and p.get("name") == EXPERT_NAME)
    ]
    if not kept:
        MARKET_MANIFEST.unlink()
        return 0
    data["plugins"] = kept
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
        frontmatter = shared[rel].read_text(encoding="utf-8-sig").split("---\n", 2)
        if len(frontmatter) != 3 or frontmatter[0]:
            raise ValueError(f"无效的专家角色 frontmatter：{rel}")
        fields = {}
        for line in frontmatter[1].splitlines():
            key, _, value = line.partition(":")
            if key in ("name", "description"):
                fields[key] = value.strip()
        if fields.get("name") != name or not fields.get("description"):
            raise ValueError(f"专家角色 name/description 缺失或与注册 ID 不符：{rel}")
        instructions = (
            f"你是原生子代理 {name}。开工须读取同一角色包中的下列原件并按其职责执行。\n"
            f"角色文件：{(bundle / rel).as_posix()}\n"
            f"共享派工与交接规程：{(bundle / protocol).as_posix()}\n"
            "将上级给出的任务、目标仓库和读写范围视为本轮边界。"
            "Codex 子代理身份不等同于 CallWarden 注册身份。"
            "模拟和只读任务只做获准的工作，治理动作以独立授权和权威回执为准。"
        )
        values = {"name": name, "description": fields["description"], "developer_instructions": instructions}
        toml = "\n".join(f"{key} = {json.dumps(value, ensure_ascii=False)}" for key, value in values.items())
        plan[codex_home / "agents" / f"{name}.toml"] = CODEX_AGENT_MARKER + (toml + "\n").encode("utf-8")
    entry = CODEX_EXPERT_SKILL.read_bytes()
    if CODEX_SKILL_MARKER not in entry:
        raise ValueError(f"原生入口缺少安装标记：{CODEX_EXPERT_SKILL}")
    plan[skill / "SKILL.md"] = entry
    return plan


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
            if not old.startswith(CODEX_AGENT_MARKER):
                raise ValueError(f"保留已有自定义代理：{dest}")
        pending[dest] = expected
        reason = "缺失" if old is None else "内容不同"
        problems.append(f"{reason} {dest.relative_to(codex_home).as_posix()}")
    if write:
        for dest, data in pending.items():
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as stream:
                staged = Path(stream.name)
                stream.write(data)
            try:
                staged.replace(dest)
            finally:
                staged.unlink(missing_ok=True)
    return len(plan), problems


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


def targets(host: str) -> list[tuple[str, Path, dict[str, Path]]]:
    """组装 (标签, 落点, 计划) 三元组。host 取 all/skills/expert/codex/codex-expert/trae。"""
    out: list[tuple[str, Path, dict[str, Path]]] = []
    if host in ("all", "skills"):
        for pkg in SKILL_PACKAGES:
            out.append((f"workbuddy-skills/{pkg}", WB_SKILLS / pkg, _skill_plan(pkg)))
    if host == "trae" or (host == "all" and trae_installed()):
        for pkg in SKILL_PACKAGES:
            out.append((f"trae-skills/{pkg}", TRAE_SKILLS / pkg, _skill_plan(pkg)))
    if host in ("all", "expert"):
        version = expert_version()
        plan = _expert_plan()
        out.append((f"workbuddy-market/{EXPERT_NAME}", WB_MARKET / EXPERT_NAME, plan))
        if version:
            # 实际加载的是 cache 副本；只写 marketplaces 不生效（已实测）。
            out.append((f"workbuddy-cache/{EXPERT_NAME}@{version}", WB_CACHE / EXPERT_NAME / version, plan))
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="挂载跨宿主技能包与专家团，并检查漂移")
    parser.add_argument("--check", action="store_true", help="只比对不落盘（默认行为）")
    parser.add_argument("--apply", action="store_true", help="写入落点")
    parser.add_argument(
        "--uninstall", action="store_true", help="卸载落点（仅 expert/trae；与 --apply/--check 互斥）"
    )
    parser.add_argument(
        "--host",
        default="all",
        choices=("all", "skills", "expert", "codex", "codex-expert", "trae"),
        help=(
            "只处理某类目标（指装什么，非装到哪个产品）："
            "skills=WorkBuddy 技能(~/.workbuddy/skills)，"
            "expert=WorkBuddy 专家团(~/.workbuddy/plugins)，"
            "codex=AGENTS.md 注入段，codex-expert=Codex 原生代理与调用技能，"
            "trae=Trae CN 技能目录，all=以上全部"
        ),
    )
    parser.add_argument(
        "--check-source",
        action="store_true",
        help="只校验仓内源可合成（不依赖宿主落点，CI 用）",
    )
    parser.add_argument("--json", action="store_true", help="输出 JSON（CI 解析用）")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:  # --help → 0；用法错 → argparse 抛 2，统一转 64
        return EXIT_OK if not exc.code else EXIT_USAGE

    if args.uninstall:
        # 卸载不需要仓内源（注册表按名字移除，不读 plugin.json），故放在前置检查前。
        if args.apply or args.check:
            # --check 是只读契约：与卸载并存会静默删文件，必须拒绝。
            print("失败：--uninstall 与 --apply/--check 互斥", file=sys.stderr)
            return EXIT_USAGE
        if args.host not in ("expert", "trae"):
            # 只放行已实现完整卸载语义的落点；all 若只清一半却报成功，比报错更危险。
            print(
                f"失败：--uninstall 仅支持 --host expert|trae（收到 {args.host}）；"
                "skills/codex/all 暂无自动卸载，请手动清理。",
                file=sys.stderr,
            )
            return EXIT_USAGE
        removed: list[str] = []
        remaining: int | None = None
        if args.host == "expert":
            for dest in (WB_MARKET / EXPERT_NAME, WB_CACHE / EXPERT_NAME):
                if dest.is_dir():
                    shutil.rmtree(dest)
                    removed.append(str(dest))
            remaining = marketplace_uninstall()
            summary = f"删除 {len(removed)} 个落点目录，注册表剩余 {remaining} 个条目"
        else:
            # 卸载不依赖 trae_installed()：目录残缺时也要能清残留。
            for pkg in SKILL_PACKAGES:
                dest = TRAE_SKILLS / pkg
                if dest.is_dir():
                    shutil.rmtree(dest)
                    removed.append(str(dest))
            summary = f"删除 {len(removed)} 个技能目录"
        print(f"UNINSTALL {args.host}：{summary}")
        for path in removed:
            print(f"  removed {path}")
        if args.json:
            payload = {"ok": True, "host": args.host, "removed": removed}
            if remaining is not None:
                payload["registry_plugins"] = remaining
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        return EXIT_OK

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
            plans[EXPERT_NAME] = _expert_plan()
            codex_files = len(codex_expert_plan(CODEX_HOME))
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
        return EXIT_OK

    results = []
    drifted = 0
    if args.host in ("all", "codex"):
        try:
            problems = agents_diff()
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
            written = agents_apply()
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
