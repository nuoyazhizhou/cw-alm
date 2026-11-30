import shutil
import tomllib

from tools import mount


def test_installs_six_native_roles_with_the_shared_package(tmp_path, monkeypatch):
    monkeypatch.setattr(mount, "CODEX_HOME", tmp_path)
    unrelated = tmp_path / "agents" / "custom.toml"
    unrelated.parent.mkdir()
    unrelated.write_bytes(b"name = 'custom'\n")
    guidance = tmp_path / "AGENTS.md"
    guidance.write_bytes(b"personal guidance\n")

    assert mount.main(["--apply", "--host", "codex-expert"]) == 0
    assert mount.main(["--check", "--host", "codex-expert"]) == 0

    bundle = tmp_path / "skills" / "callwarden-alm" / "references" / "role-pack"
    native = sorted((tmp_path / "agents").glob("callwarden-alm-*.toml"))
    assert len(native) == 6
    for path in native:
        role = tomllib.loads(path.read_text(encoding="utf-8"))
        assert role["name"] == path.stem
        source = f"agents/{path.stem}.md"
        assert (bundle / source).read_bytes() == (mount.EXPERT_ROOT / source).read_bytes()
        assert (bundle / source).as_posix() in role["developer_instructions"]
        assert role["description"]
    protocol = "docs/dispatch-protocol.md"
    assert (bundle / protocol).read_bytes() == (mount.EXPERT_ROOT / protocol).read_bytes()
    entry = tmp_path / "skills" / "callwarden-alm" / "SKILL.md"
    assert entry.read_bytes() == mount.CODEX_EXPERT_SKILL.read_bytes()
    assert unrelated.read_bytes() == b"name = 'custom'\n"
    assert guidance.read_bytes() == b"personal guidance\n"

    (bundle / protocol).write_bytes(b"out of date")
    assert mount.main(["--check", "--host", "codex-expert"]) == 2
    assert (bundle / protocol).read_bytes() == b"out of date"
    assert mount.main(["--apply", "--host", "codex-expert"]) == 0
    assert mount.main(["--check", "--host", "codex-expert"]) == 0


def test_native_install_keeps_conflicting_personal_role(tmp_path, monkeypatch):
    monkeypatch.setattr(mount, "CODEX_HOME", tmp_path)
    personal = tmp_path / "agents" / "callwarden-alm-team-lead.toml"
    personal.parent.mkdir()
    personal.write_bytes(b"name = 'personal-lead'\n")

    assert mount.main(["--apply", "--host", "codex-expert"]) == 2
    assert personal.read_bytes() == b"name = 'personal-lead'\n"
    assert not (tmp_path / "skills").exists()


def test_check_source_detects_missing_team_skill(tmp_path, monkeypatch, capsys):
    skill_root = tmp_path / "skills"
    shutil.copytree(mount.SKILLS_ROOT, skill_root)
    monkeypatch.setattr(mount, "SKILLS_ROOT", skill_root)
    (skill_root / mount.TEAM_PACKAGE / "SKILL.md").unlink()

    assert mount.main(["--check-source"]) == 2
    assert "callwarden-alm" in capsys.readouterr().err
