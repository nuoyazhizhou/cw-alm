"""Trae 挂载与卸载闭环（--host trae）。

钉死两件事：

1. ``--uninstall --host trae`` 必须真删 4 个技能目录，让 ``--check`` 回到全缺；
2. ``--uninstall`` 不能与 ``--check`` 并存——否则「只读检查」会静默删文件。
"""

import pytest

from tools import mount


def _isolate_trae(tmp_path, monkeypatch):
    """把 Trae 落点指向临时目录，避免触碰真实 ~/.trae-cn。"""
    monkeypatch.setattr(mount, "TRAE_HOME", tmp_path / ".trae-cn")
    monkeypatch.setattr(mount, "TRAE_SKILLS", tmp_path / ".trae-cn" / "skills")


def test_trae_apply_uninstall_cycle(tmp_path, monkeypatch):
    """apply → check OK → uninstall → 全缺 → 幂等。"""
    _isolate_trae(tmp_path, monkeypatch)
    assert mount.main(["--check", "--host", "trae"]) == 2

    assert mount.main(["--apply", "--host", "trae"]) == 0
    assert mount.main(["--check", "--host", "trae"]) == 0

    assert mount.main(["--uninstall", "--host", "trae"]) == 0
    for pkg in mount.SKILL_PACKAGES:
        assert not (mount.TRAE_SKILLS / pkg).exists()
    assert mount.main(["--check", "--host", "trae"]) == 2

    # 重复卸载不报错。
    assert mount.main(["--uninstall", "--host", "trae"]) == 0


def test_uninstall_rejects_check_and_unknown_host(tmp_path, monkeypatch):
    """--check 与卸载互斥，未知目标直接拒绝。"""
    _isolate_trae(tmp_path, monkeypatch)
    assert mount.main(["--apply", "--host", "trae"]) == 0

    assert mount.main(["--uninstall", "--check", "--host", "trae"]) == 64
    assert mount.main(["--uninstall", "--host", "workbuddy"]) == 64

    # 被拒绝的命令都必须保持落点完好。
    assert mount.main(["--check", "--host", "trae"]) == 0


@pytest.mark.parametrize("write_mode", ["--apply", "--uninstall"])
@pytest.mark.parametrize("read_mode", ["--check", "--check-source"])
def test_read_modes_reject_write_modes_without_changing_files(
    tmp_path, monkeypatch, write_mode, read_mode
):
    _isolate_trae(tmp_path, monkeypatch)
    assert mount.main(["--apply", "--host", "trae"]) == 0
    entry = mount.TRAE_SKILLS / mount.TEAM_PACKAGE / "SKILL.md"
    entry.write_bytes(b"local edits")

    assert mount.main([write_mode, read_mode, "--host", "trae"]) == 64
    assert entry.read_bytes() == b"local edits"
