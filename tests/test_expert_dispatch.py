"""Guard portable ALM roles and their WorkBuddy projection."""

import json
from pathlib import Path

from tools import mount


PROTOCOL = Path("docs/dispatch-protocol.md")
WORKBUDDY_ADAPTER = Path("docs/workbuddy-adapter.md")
REVIEWER = Path("agents/callwarden-alm-reviewer.md")


def read_expert_file(path: Path) -> str:
    return (mount.EXPERT_ROOT / path).read_text(encoding="utf-8-sig")


def table_rows(document: str) -> list[list[str]]:
    return [
        [cell.strip() for cell in line.strip("|").split("|")]
        for line in document.splitlines()
        if line.startswith("| ")
    ]


def test_every_mounted_role_reads_the_shared_dispatch_protocol(tmp_path):
    manifest = json.loads(read_expert_file(mount.EXPERT_PLUGIN))
    settings = json.loads(read_expert_file(Path("settings.json")))
    team = manifest["teamInfo"]
    role_files = [Path(path) for path in manifest["agents"]]
    assert [path.stem for path in role_files] == [team["leadAgent"], *team["memberAgents"]]
    assert settings["agent"] == team["leadAgent"] == manifest["agentName"]

    targets = mount.targets("expert")
    assert len(targets) == 2
    for label, _, plan in targets:
        destination = tmp_path / label
        mount.apply(plan, destination)
        assert not mount.diff(plan, destination)
        assert (destination / PROTOCOL).is_file()
        assert (destination / WORKBUDDY_ADAPTER).is_file()
        for path in role_files:
            prompt = (destination / path).read_text(encoding="utf-8-sig")
            assert f"](../{PROTOCOL.as_posix()})" in prompt


def test_roles_can_be_loaded_without_a_host_manifest(tmp_path):
    roles = {
        "team-lead": ("标准工作流程（SOP）", "追溯矩阵"),
        "planner": ("合同", "门禁四件套"),
        "executor": ("report 四查", "45 分钟检查点"),
        "reviewer": ("覆盖矩阵", "未覆盖路径"),
        "tester": ("六条件判据", "证据文件固定八段"),
        "adjudicator": ("lease 三元组", "状态复读"),
    }
    host_tools = ("WorkBuddy", ".workbuddy", "TeamCreate", "SendMessage", "subagent_type")
    protocol = read_expert_file(PROTOCOL)
    portable_root = tmp_path / "portable ALM"
    portable_protocol = portable_root / PROTOCOL
    portable_protocol.parent.mkdir(parents=True)
    portable_protocol.write_text(protocol, encoding="utf-8")
    for role, content in roles.items():
        path = Path("agents") / f"callwarden-alm-{role}.md"
        portable_role = portable_root / path
        portable_role.parent.mkdir(exist_ok=True)
        portable_role.write_text(read_expert_file(path), encoding="utf-8")
        prompt = portable_role.read_text(encoding="utf-8")
        reference = f"../{PROTOCOL.as_posix()}"
        assert f"]({reference})" in prompt
        assert (portable_role.parent / reference).resolve() == portable_protocol.resolve()
        assert (portable_role.parent / reference).read_text(encoding="utf-8") == protocol
        assert all(detail in prompt for detail in content)
        assert all(tool not in prompt for tool in host_tools)
    assert all(tool not in protocol for tool in host_tools)
    assert "独立 agent 会话" in protocol
    assert "kernel/cw-gates.md" in protocol


def test_reviewer_declares_matching_verdict_values():
    outcomes = [
        row[:2]
        for row in table_rows(read_expert_file(REVIEWER))
        if row[0] in {"`PASS`", "`BLOCKED`"}
    ]
    assert outcomes == [["`PASS`", "`pass`"], ["`BLOCKED`", "`block`"]]


def test_review_and_adjudication_return_share_one_remediation_route():
    returns = [
        row for row in table_rows(read_expert_file(PROTOCOL))
        if "`reviewer_blocked`" in row[0] or "`adjudicator_returned`" in row[0]
    ]
    assert len(returns) == 1
    outcome, action, constraint = returns[0]
    assert "`reviewer_blocked`" in outcome and "`adjudicator_returned`" in outcome
    assert "`fix_defect`" in action and "Executor" in action
    assert "`task_id`" in constraint and "`finding_id`" in constraint


def test_missing_test_case_routes_to_implementation_after_return():
    gap = next(row for row in table_rows(read_expert_file(PROTOCOL)) if "`GAP`" in row[0])
    _, action, constraint = gap
    assert "Adjudicator 核验退回" in action and "Executor" in action
    assert "超出获准范围时先由 Planner 修订" in constraint
