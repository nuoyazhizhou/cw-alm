"""Check the portable dispatch instructions as delivered, without launching agents."""

import pytest

from tools import mount


@pytest.fixture(scope="module")
def dispatch(tmp_path_factory):
    home = tmp_path_factory.mktemp("codex")
    projection = mount.codex_expert_plan(home)
    root = home / "skills/callwarden-alm/references/role-pack"

    def document(relative):
        source = (mount.EXPERT_ROOT / relative).read_bytes()
        assert projection[root / relative] == source
        return source.decode("utf-8-sig")

    protocol = document("docs/dispatch-protocol.md")
    lead = document("agents/callwarden-alm-team-lead.md")
    section = protocol.split("## 派工与回执", 1)[1].split("## ", 1)[0]
    cases = dict(line[2:-2].split(" | ", 1) for line in section.splitlines()
                 if line.startswith("| ") and line.endswith(" |"))
    return protocol, lead, section, cases


def test_cold_dispatch_reaches_independent_review_and_other_hosts(dispatch):
    _, lead, section, cases = dispatch
    cold = cases["冷启动"]
    for text in (cold, lead):
        assert '默认 `fork_turns="none"`' in text
        assert 'fork_turns="all"' not in text
    assert "含独立 Reviewer" in cold and "跨任务必须新会话" in cold
    assert "等效空上下文" in cold and "无法隔离则阻断" in cold
    assert "不会因本文自动执行隔离" in section


def test_resume_requires_all_bindings_and_permission(dispatch):
    protocol, lead, _, cases = dispatch
    resume = cases["同任务恢复"]
    for field in ("工作区实例", "task_id", "步骤", "角色", "dispatch_id", "执行树",
                  "代码和合同版本", "快照及授权", "next_session", "must_be_new_session=false",
                  "身份独立性"):
        assert field in resume
    assert "仅当" in resume and "才可续用原会话" in resume
    assert "原件版本、`next_session`、授权及独立性" in lead

    worktree = protocol.split("### 单卡单候选工作树与回收", 1)[1].split("## ", 1)[0]
    for field in ("一个候选工作树", "一个写入者", "绝对路径", "分支", "负责人", "基线", "回收人"):
        assert field in worktree
    assert "未登记不得创建或接管" in worktree
    for token in ("code_revision", "内容 SHA", "漂移", "停办"):
        assert token in worktree
    assert "一次性副本或例外树" in worktree and "回收人" in worktree
    for token in ("名额不足", "回执", "释放运行槽", "串行"):
        assert token in worktree
    assert "过期或已关单派工不重复执行" in worktree
    for token in ("closed/completed", "在办租约", "已合入须去重", "禁止强删", "批量 prune",
                  "误删主树", "已关单", "已集成", "已回收"):
        assert token in worktree
    template = worktree.split("交棒模板", 1)[1]
    for field in ("canonical 治理根", "候选树绝对路径", "目标主分支", "派工号", "task_id",
                  "step_id", "assignment_id", "合同", "code_revision", "run_revision",
                  "证据目录", "读写边界", "本人身份", "下一棒", "下一动作"):
        assert field in template
    assert "C:\\" not in template and "C:/" not in template


def test_changed_inputs_invalidate_resume(dispatch):
    _, lead, _, cases = dispatch
    changed = cases["变更或不明"]
    for reason in ("绑定不符", "权限过期", "版本或来源变化", "字段缺失"):
        assert reason in changed
    assert "必须新会话时禁止复用" in changed
    assert "停用旧上下文，交主理人内部复核" in changed
    assert "未获放行不执行" in changed and "停止复用并内部核查" in lead


def test_references_preserve_originals_and_live_checks(dispatch):
    protocol, lead, section, _ = dispatch
    for field in ("角色包与规程来源和版本", "治理根", "worktree", "code_revision",
                  "读写边界", "依赖放行证据", "task_id", "step_id", "Task/Role Contract",
                  "快照引用", "半成品", "接收者可读", "findings 全文", "来源及证据"):
        assert field in section
    assert "补取完整原件，否则阻断" in section
    assert "摘要不能代替 daemon prompt、正式交接、证据或每次写前的实时门禁" in section
    assert "不重放历史日志，不重复轮询" in section and "巡检及写后复读" in section
    assert "只加载当前阶段所需章节" in lead
    for safeguard in ("本人 `adjudicator` 租约", "另取本人 `reviewer` 作用域租约",
                      "source_handoff_event_id", "4–6 分钟", "固定写通道"):
        assert safeguard in protocol
