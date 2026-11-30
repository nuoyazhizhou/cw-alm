import json

import pytest

from tools import mount


@pytest.fixture
def homes(tmp_path, monkeypatch):
    monkeypatch.setattr(mount.Path, "home", classmethod(lambda cls: tmp_path))
    for profile in mount.PORTABLE_HOSTS.values():
        if profile.config_env:
            monkeypatch.delenv(profile.config_env, raising=False)
    wb = tmp_path / ".workbuddy"
    codex = tmp_path / ".codex"
    trae = tmp_path / ".trae-cn"
    agy = tmp_path / ".gemini"
    marketplace = wb / "plugins" / "marketplaces" / "my-experts"
    for name, path in {
        "WB_SKILLS": wb / "skills",
        "WB_MARKETPLACE": marketplace,
        "WB_MARKET": marketplace / "plugins",
        "WB_CACHE": wb / "plugins" / "cache" / "my-experts",
        "MARKET_MANIFEST": marketplace / ".codebuddy-plugin" / "marketplace.json",
        "WB_EXPERTS_ROOT": wb / "experts" / "custom",
        "WB_ACCOUNT_SNAPSHOT": wb / "storage" / "skeleton" / "account-snapshot.json",
        "CODEX_HOME": codex,
        "CODEX_AGENTS": codex / "AGENTS.md",
        "TRAE_HOME": trae,
        "TRAE_SKILLS": trae / "skills",
        "AGY_HOME": agy,
        "AGY_PLUGINS": agy / "config" / "plugins",
        "AGY_EXPERT_DIR": agy / "config" / "plugins" / mount.EXPERT_NAME,
    }.items():
        monkeypatch.setattr(mount, name, path)
    trae.mkdir()
    (trae / "argv.json").write_bytes(b"{}")
    (agy / "antigravity").mkdir(parents=True)
    return tmp_path


def _snapshot(root):
    return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}


@pytest.mark.parametrize("host", mount.HOSTS)
def test_each_host_installs_checks_uninstalls_and_reinstalls(homes, host, capsys):
    target = ["--host", host]
    assert mount.main(["--check", *target]) == 2
    assert mount.main(["--apply", *target]) == 0
    assert mount.main(["--check", *target]) == 0
    if host == "all":
        assert (mount.TRAE_SKILLS / mount.TEAM_PACKAGE / "SKILL.md").is_file()
        assert mount.AGY_EXPERT_DIR.is_dir()
    capsys.readouterr()
    assert mount.main(["--uninstall", "--json", *target]) == 0
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["ok"] and receipt["host"] == host
    assert receipt["removed_sections"] == (3 if host in ("all", "codex") else 0)
    assert mount.main(["--check", *target]) == 2
    cleaned = _snapshot(homes)
    assert mount.main(["--uninstall", *target]) == 0
    assert _snapshot(homes) == cleaned
    assert mount.main(["--apply", *target]) == 0
    assert mount.main(["--check", *target]) == 0


@pytest.mark.parametrize("encoding", ["utf-8-sig", "gbk"])
def test_codex_uninstall_preserves_personal_bytes_and_native_experts(homes, encoding):
    assert mount.main(["--apply", "--host", "codex-expert"]) == 0
    raw = "# 我的指令\r\n<!-- personal:begin -->\r\n".encode(encoding)
    rule = mount.snippet_text("requirements-cw").replace("\n", "\r\n").encode("ascii", "ignore")
    tail = "保留正文和 CRLF。\r\n<!-- personal:end -->\r\n".encode("gbk" if encoding == "gbk" else "utf-8")
    mount.CODEX_AGENTS.write_bytes(raw + rule + b"\r\n" + tail)
    assert mount.main(["--uninstall", "--host", "codex"]) == 0
    assert mount.CODEX_AGENTS.read_bytes() == raw + tail
    assert mount.main(["--check", "--host", "codex-expert"]) == 0


def test_codex_expert_uninstall_preserves_personal_skill_and_same_name_agent(homes):
    assert mount.main(["--apply", "--host", "codex"]) == 0
    assert mount.main(["--apply", "--host", "codex-expert"]) == 0
    agent = mount.CODEX_HOME / "agents" / f"{mount.EXPERT_NAME}-team-lead.toml"
    agent.write_bytes(b"name = 'personal-lead'\n")
    personal = mount.CODEX_HOME / "skills" / mount.EXPERT_NAME / "my-notes.md"
    personal.write_bytes(b"personal note")
    guidance = mount.CODEX_AGENTS.read_bytes()
    known_agent = agent.with_name(f"{mount.EXPERT_NAME}-reviewer.toml")
    known_agent.write_bytes(known_agent.read_bytes().replace(b"\n", b"\r\n"))

    assert mount.main(["--uninstall", "--host", "codex-expert"]) == 0
    assert agent.read_bytes() == b"name = 'personal-lead'\n"
    assert personal.read_bytes() == b"personal note"
    assert not known_agent.exists()
    assert not (personal.parent / "SKILL.md").exists()
    assert not (personal.parent / "references" / "role-pack").exists()
    assert mount.CODEX_AGENTS.read_bytes() == guidance


@pytest.mark.parametrize("blocked_by", ["occupied", "unclosed"])
def test_all_preflights_before_removing_any_installation(homes, blocked_by):
    assert mount.main(["--apply", "--host", "all"]) == 0
    if blocked_by == "occupied":
        marker = mount.WB_CACHE / mount.EXPERT_NAME / "older-version" / ".in_use" / "123"
        marker.parent.mkdir(parents=True)
        marker.write_bytes(b"active")
    else:
        mount.CODEX_AGENTS.write_bytes(b"personal\r\n<!-- code-review-cw:begin -->\r\n")
    before = _snapshot(homes)

    assert mount.main(["--uninstall", "--host", "all"]) == 2
    assert _snapshot(homes) == before


def test_all_removes_trae_residue_without_host_marker(homes):
    (mount.TRAE_HOME / "argv.json").unlink()
    assert mount.main(["--apply", "--host", "trae"]) == 0
    other = mount.TRAE_SKILLS / "personal" / "SKILL.md"
    other.parent.mkdir()
    other.write_bytes(b"personal")

    assert mount.main(["--uninstall", "--host", "all"]) == 0
    assert mount.main(["--check", "--host", "trae"]) == 2
    assert other.read_bytes() == b"personal"


def test_qoder_editions_use_separate_configurations(homes, monkeypatch):
    cn, international = homes / "cn", homes / "international"
    monkeypatch.setenv("QODERCN_CONFIG_DIR", str(cn))
    monkeypatch.setenv("QODER_CONFIG_DIR", str(international))
    assert mount.main(["--apply", "--host", "qoder-cn"]) == 0
    assert mount.main(["--apply", "--host", "qoder"]) == 0
    role = "callwarden-alm-team-lead"
    for root in (cn, international):
        asset = root / "skills" / mount.TEAM_PACKAGE / "references" / f"{role}.md"
        assert asset.read_bytes() == (mount.EXPERT_ROOT / "agents" / f"{role}.md").read_bytes()
        assert asset.as_posix() in (root / "agents" / f"{role}.md").read_text(encoding="utf-8")
    assert mount.main(["--uninstall", "--host", "qoder-cn"]) == 0
    assert mount.main(["--check", "--host", "qoder"]) == 0


def test_portable_install_keeps_existing_personal_role(homes):
    personal = homes / ".qoder-cn" / "agents" / "callwarden-alm-team-lead.md"
    personal.parent.mkdir(parents=True)
    personal.write_bytes(b"personal role")
    assert mount.main(["--apply", "--host", "qoder-cn"]) == 2
    assert mount.main(["--uninstall", "--host", "qoder-cn"]) == 0
    assert personal.read_bytes() == b"personal role"
    assert not (personal.parent.parent / "skills").exists()


@pytest.mark.parametrize("host", [name for name, profile in mount.PORTABLE_HOSTS.items() if profile.project_dir])
def test_project_mount_uses_shared_roles_and_preserves_personal_files(homes, host):
    project = homes / "workspace"
    project.mkdir()
    profile = mount.PORTABLE_HOSTS[host]
    root = project / profile.project_dir
    target = ["--host", host, "--project", str(project)]
    assert mount.main(["--apply", *target]) == 0
    assert mount.main(["--check", *target]) == 0
    assert not (homes / profile.user_dir).exists()

    skill = root / "skills" / mount.TEAM_PACKAGE
    agent_files = sorted((root / "agents").glob("*"))
    assert len(agent_files) == (6 if profile.agent_format else 0)
    for agent in agent_files:
        role = skill / "references" / f"{agent.stem}.md"
        assert role.read_bytes() == (mount.EXPERT_ROOT / "agents" / role.name).read_bytes()
        content = agent.read_text(encoding="utf-8")
        assert str(project) not in content
        assert role.relative_to(project).as_posix() in content
        if profile.agent_format == "kiro":
            assert "file://" + role.relative_to(project).as_posix() in json.loads(content)["resources"]
        if profile.agent_format == "opencode":
            assert "mode: subagent\n" in content

    personal = skill / "notes.md"
    personal.write_bytes(b"personal notes")
    assert mount.main(["--uninstall", *target]) == 0
    assert personal.read_bytes() == b"personal notes"
    assert not any(agent.exists() for agent in agent_files)
    assert mount.main(["--check", *target]) == 2
    assert mount.main(["--apply", *target]) == 0
    assert mount.main(["--check", *target]) == 0
    assert personal.read_bytes() == b"personal notes"


def test_portable_install_keeps_same_name_personal_skill(homes):
    personal = homes / ".cursor" / "skills" / mount.TEAM_PACKAGE / "SKILL.md"
    personal.parent.mkdir(parents=True)
    personal.write_bytes(b"personal skill")
    before = _snapshot(homes)
    assert mount.main(["--apply", "--host", "cursor"]) == 2
    assert mount.main(["--uninstall", "--host", "cursor"]) == 0
    assert _snapshot(homes) == before


def test_qoderwork_supports_user_scope(homes):
    assert mount.main(["--apply", "--host", "qoderwork", "--project", str(homes)]) == 64
    assert not (homes / ".qoderwork").exists()
