"""P3-C context compaction guards for the cw-alm role pack.

Verifies that role files stay lean and reference shared protocol sections,
that the pack remains host-agnostic and portable without the Call Warden source
tree, that cold dispatch and reuse invalidation rules survive, and that the
managed markers and Codex/portable projections are unchanged.
"""

import re
import shutil
from pathlib import Path

from tools import mount

PACKAGE = mount.EXPERT_ROOT
PROTOCOL = Path("docs/dispatch-protocol.md")
SKILL = Path("skills/callwarden-alm/SKILL.md")
ROLE_IDS = ("team-lead", "planner", "executor", "reviewer", "tester", "adjudicator")
ROLE_LOCAL_QUOTE = "改动点 × 调用方 × 测试覆盖 × 缺口"
ROLE_BUDGETS = {
    "team-lead": 7000,
    "planner": 3200,
    "executor": 3200,
    "reviewer": 3200,
    "tester": 3500,
    "adjudicator": 3200,
}


def read_package_file(relative: Path) -> str:
    return (PACKAGE / relative).read_text(encoding="utf-8-sig")


def read_skill_entry() -> str:
    return (mount.REPO_ROOT / SKILL).read_text(encoding="utf-8-sig")


def role_text(role: str) -> str:
    return read_package_file(Path("agents") / f"callwarden-alm-{role}.md")


def test_role_files_reference_shared_protocol_sections():
    protocol = read_package_file(PROTOCOL)
    headings = set()
    for line in protocol.splitlines():
        match = re.match(r"#{2,4}\s+(.*)", line)
        if match:
            headings.add(match.group(1).strip())
    for role in ROLE_IDS:
        text = role_text(role)
        assert "](../docs/dispatch-protocol.md)" in text, role
        quoted = set(re.findall(r"「([^」]+)」", text))
        assert quoted - {ROLE_LOCAL_QUOTE} <= headings, (role, quoted - headings)
        assert "开工能力预检" in quoted, role


def test_role_files_stay_lean_and_delegate_protocol_details():
    total = 0
    for role in ROLE_IDS:
        raw = (PACKAGE / "agents" / f"callwarden-alm-{role}.md").read_bytes()
        assert len(raw) <= ROLE_BUDGETS[role], (role, len(raw))
        total += len(raw)
        text = raw.decode("utf-8-sig")
        assert "| 场景 | 会话与核验 |" not in text, role
        assert "| Agent ID | 名字 |" not in text, role
        assert "## 六条件判据" not in text, role
    assert total <= 22000, total


def test_readme_keeps_role_contract_and_optional_upstream_dependencies():
    readme = read_package_file(Path("README.md"))
    for name in ("钟守一", "蓝图远", "郑兑现", "柯明察", "纪有据", "裴定论"):
        assert name in readme, name
    for role in ROLE_IDS:
        assert role in readme, role
    for link in (
        "docs/dispatch-protocol.md",
        "docs/dispatch-flow.md",
        "docs/runbook-short-task-mode.md",
        "docs/workbuddy-adapter.md",
    ):
        assert f"]({link})" in readme, link
    assert "共享流程只维护在" in readme
    assert "角色文件只保留职责、独立性与动作入口" in readme
    assert "存在时可参考" in readme
    assert "不要求本机路径或上游源树" in readme
    assert "计划/范围缺陷内部修订" in readme
    assert "范围和计划缺陷交 Planner" not in readme
    assert "| 收口 |" not in readme
    assert ".agents/skills/" not in readme


def test_copied_role_pack_resolves_links_without_repo(tmp_path):
    copied = tmp_path / "portable-pack"
    shutil.copytree(PACKAGE, copied)
    readme = (copied / "README.md").read_text(encoding="utf-8-sig")
    for target in re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", readme):
        if "://" in target:
            continue
        assert (copied / target).is_file(), target
    for role in ROLE_IDS:
        role_path = copied / "agents" / f"callwarden-alm-{role}.md"
        text = role_path.read_text(encoding="utf-8-sig")
        reference = role_path.parent / "../docs/dispatch-protocol.md"
        assert reference.resolve() == (copied / PROTOCOL).resolve()
        assert "](../docs/dispatch-protocol.md)" in text
        assert "C:\\" not in text and "C:/" not in text
        assert ".agents/skills/" not in text


def test_skill_entry_keeps_cold_dispatch_and_reuse_invalidation():
    skill = read_skill_entry()
    protocol = read_package_file(PROTOCOL)
    lead = role_text("team-lead")
    assert '默认 `fork_turns="none"`（空历史）' in protocol
    assert 'fork_turns="all"' not in protocol
    assert "跨任务必须新会话" in protocol
    assert "无法隔离则阻断" in protocol
    assert "必须新会话时禁止复用" in protocol
    assert "停用旧上下文，交主理人内部复核" in protocol
    assert "冷启动用空历史新会话" in skill
    assert "变更或不明按规程停用旧上下文" in skill
    assert "无法隔离则阻断" in lead
    assert "停止复用并内部核查" in lead


def test_skill_entry_remains_host_agnostic_and_gate_aware():
    skill = read_skill_entry()
    protocol = read_package_file(PROTOCOL)
    for name, text in (("SKILL.md", skill), ("dispatch-protocol.md", protocol)):
        for tool in ("WorkBuddy", ".workbuddy", "TeamCreate", "SendMessage", "subagent_type", "C:\\", "C:/"):
            assert tool not in text, (name, tool)
    assert "G1–G6" in skill
    assert "reviewer 与 executor 身份必须不同" in skill
    assert "本会话自己注册的身份" in skill
    assert "不跨会话借身份" in skill
    assert "角色包未完整安装" in skill
    assert "references/dispatch-protocol.md" in skill


def test_managed_markers_and_projections_survive_slimming(tmp_path):
    source_skill = (mount.REPO_ROOT / SKILL).read_bytes()
    assert mount.PORTABLE_MARKER not in source_skill
    portable_root = tmp_path / "portable"
    portable_plan = mount._portable_plan(mount.PORTABLE_HOSTS["claude"], portable_root, None)
    projected_skill = portable_plan[portable_root / "skills/callwarden-alm/SKILL.md"]
    assert projected_skill == source_skill + b"\n" + mount.PORTABLE_MARKER + b"\n"
    assert (
        portable_plan[portable_root / "skills/callwarden-alm/references/dispatch-protocol.md"]
        == (PACKAGE / PROTOCOL).read_bytes()
    )

    codex_home = tmp_path / "codex"
    codex_plan = mount.codex_expert_plan(codex_home)
    bundle = codex_home / "skills/callwarden-alm/references/role-pack"
    for relative in (
        "README.md",
        "docs/dispatch-protocol.md",
        "docs/dispatch-flow.md",
        "docs/runbook-short-task-mode.md",
        "docs/workbuddy-adapter.md",
    ):
        assert codex_plan[bundle / relative] == (PACKAGE / relative).read_bytes(), relative
    for role in ROLE_IDS:
        relative = f"agents/callwarden-alm-{role}.md"
        assert codex_plan[bundle / relative] == (PACKAGE / relative).read_bytes(), relative
        toml = codex_plan[codex_home / "agents" / f"callwarden-alm-{role}.toml"]
        assert toml.startswith(mount.CODEX_AGENT_MARKER), role
    entry = codex_plan[codex_home / "skills/callwarden-alm/SKILL.md"]
    assert entry == (mount.REPO_ROOT / "tools/codex/SKILL.md").read_bytes()
    assert mount.CODEX_SKILL_MARKER in entry
    assert mount.CODEX_SKILL_MARKER not in source_skill
    entry_lines = entry.decode("utf-8").splitlines()
    assert entry_lines[5] == mount.CODEX_SKILL_MARKER.decode()
    entry_text = entry.decode("utf-8")
    assert "callwarden-alm-<role>" in entry_text
    for role in ROLE_IDS:
        assert f"`{role}`" in entry_text, role


def test_trimmed_roles_keep_duties_and_defect_routing(tmp_path):
    lead = role_text("team-lead")
    tester = role_text("tester")
    for token in (
        "标准工作流程（SOP）",
        "追溯矩阵",
        "dispatch_id",
        "owner_route=planner",
        "fix_defect",
        "applied_pending_close",
        "lifecycle_status=closed",
        "workflow_status=completed",
        "不写代码",
        "原文转交下一阶段，不改判、不弱化",
        "只加载当前阶段所需章节",
        "原件版本、`next_session`、授权及独立性",
    ):
        assert token in lead, token
    assert "计划/合同/范围缺陷按 `owner_route=planner` 走内部修订" in lead
    for token in (
        "六条件判据",
        "证据文件固定八段",
        "CARGO_TARGET_DIR",
        "不刷绿",
        "GAP",
        "BLOCKED",
        "独立会话",
        "三源反查",
        "junit",
        "N/A",
        "test-cw",
    ):
        assert token in tester, token

    # 角色职责一致：主理人登记/冻结/核验/回收唯一候选树，Tester 只读复用与例外登记。
    for token in (
        "单卡单候选工作树与回收",
        "登记唯一候选树并冻结 SHA",
        "仅 Executor 一个写入者",
        "核候选树登记",
        "只读复用候选树",
        "核 `closed/completed`、无阻塞与在办租约",
        "报告已关单/已集成/已回收",
    ):
        assert token in lead, token
    for token in (
        "只读复用已登记候选树",
        "不新建 worktree、不切分支、不清理",
        "一次性副本或例外树及回收人",
        "HEAD=run_revision",
        "`code_revision` 无漂移",
        "版本不符即停办",
        "不伪造干净环境",
    ):
        assert token in tester, token

    # 预算：六角色各自上限与合计不回退。
    total = 0
    for role in ROLE_IDS:
        raw = (PACKAGE / "agents" / f"callwarden-alm-{role}.md").read_bytes()
        assert len(raw) <= ROLE_BUDGETS[role], (role, len(raw))
        total += len(raw)
    assert total <= 22000, total

    # 投影可用：临时根生成 codex 投影计划，本卡改动的规程与角色文件字节一致。
    codex_home = tmp_path / "codex"
    codex_plan = mount.codex_expert_plan(codex_home)
    bundle = codex_home / "skills/callwarden-alm/references/role-pack"
    for relative in (
        "README.md",
        "docs/dispatch-protocol.md",
        "docs/dispatch-flow.md",
        "docs/runbook-short-task-mode.md",
        "docs/workbuddy-adapter.md",
    ):
        assert codex_plan[bundle / relative] == (PACKAGE / relative).read_bytes(), relative
    for role in ROLE_IDS:
        relative = f"agents/callwarden-alm-{role}.md"
        assert codex_plan[bundle / relative] == (PACKAGE / relative).read_bytes(), relative
