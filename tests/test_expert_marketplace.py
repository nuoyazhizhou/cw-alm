"""专家团 marketplace 注册守卫（专家中心可见性前置条件）。

``--apply --host expert`` 只投影文件而不写 marketplace.json 时，磁盘上的包
在 WorkBuddy 专家中心不可见（宿主会标 .orphaned_at）。这些测试把「注册必须
随 apply 自动发生、check 必须能检出未注册」钉死，防止回退成假 OK。
"""

import json

import pytest

from tools import mount


def _isolate(tmp_path, monkeypatch):
    """把三个专家落点全部指向临时目录，避免触碰真实 ~/.workbuddy。"""
    monkeypatch.setattr(mount, "WB_MARKET", tmp_path / "marketplaces" / "my-experts" / "plugins")
    monkeypatch.setattr(mount, "WB_CACHE", tmp_path / "cache" / "my-experts")
    monkeypatch.setattr(mount, "WB_MARKETPLACE", mount.WB_MARKET.parent)
    monkeypatch.setattr(mount, "MARKET_MANIFEST", mount.WB_MARKETPLACE / ".codebuddy-plugin" / "marketplace.json")
    # 无账号快照 = 宿主未登录：install-list 落点应被跳过，不能碰真实 ~/.workbuddy
    monkeypatch.setattr(mount, "WB_EXPERTS_ROOT", tmp_path / "experts" / "custom")
    monkeypatch.setattr(mount, "WB_ACCOUNT_SNAPSHOT", tmp_path / "storage" / "skeleton" / "account-snapshot.json")


def test_apply_registers_expert_and_check_detects_drift(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)

    # 全新落点：check 必须报未注册（含注册表缺失那一项）。
    assert mount.main(["--check", "--host", "expert"]) == 2
    assert not mount.MARKET_MANIFEST.exists()

    # apply 一条命令完成文件投影 + 注册。
    assert mount.main(["--apply", "--host", "expert"]) == 0
    assert mount.main(["--check", "--host", "expert"]) == 0

    data = json.loads(mount.MARKET_MANIFEST.read_text(encoding="utf-8"))
    entry = next(p for p in data["plugins"] if p["name"] == "callwarden-alm")
    assert entry["source"] == "./plugins/callwarden-alm"
    assert entry["version"] == mount.expert_version()
    assert entry["description"]


def test_check_fails_when_registry_missing_but_files_present(tmp_path, monkeypatch):
    """文件投影 OK 但注册表被删 -> 必须报漂移，不能再给假 OK。"""
    _isolate(tmp_path, monkeypatch)
    assert mount.main(["--apply", "--host", "expert"]) == 0

    mount.MARKET_MANIFEST.unlink()
    assert mount.main(["--check", "--host", "expert"]) == 2
    problems = mount.marketplace_diff()
    assert any("缺失注册表" in p for p in problems)

    # apply 能补回注册表。
    assert mount.main(["--apply", "--host", "expert"]) == 0
    assert mount.marketplace_diff() == []


def test_apply_preserves_other_experts_and_repairs_drift(tmp_path, monkeypatch):
    """注册表里别人的条目不能被覆盖；本包字段被改要报并修复。"""
    _isolate(tmp_path, monkeypatch)
    assert mount.main(["--apply", "--host", "expert"]) == 0

    data = json.loads(mount.MARKET_MANIFEST.read_text(encoding="utf-8"))
    data["plugins"].append({"name": "other-expert", "source": "./plugins/other-expert", "version": "2.0"})
    mount.MARKET_MANIFEST.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    assert mount.main(["--check", "--host", "expert"]) == 0
    assert mount.main(["--apply", "--host", "expert"]) == 0
    after = json.loads(mount.MARKET_MANIFEST.read_text(encoding="utf-8"))
    names = [p["name"] for p in after["plugins"]]
    assert "callwarden-alm" in names and "other-expert" in names

    # 篡改本包版本 -> check 报不符，apply 修回。
    after["plugins"][0]["version"] = "9.9.9"
    mount.MARKET_MANIFEST.write_text(json.dumps(after, ensure_ascii=False, indent=2), encoding="utf-8")
    assert mount.main(["--check", "--host", "expert"]) == 2
    assert any("version" in p for p in mount.marketplace_diff())
    assert mount.main(["--apply", "--host", "expert"]) == 0
    assert mount.marketplace_diff() == []


def test_orphaned_marker_is_ignored(tmp_path, monkeypatch):
    """宿主的 .orphaned_at 是运行时标记，不应造成假漂移。"""
    _isolate(tmp_path, monkeypatch)
    assert mount.main(["--apply", "--host", "expert"]) == 0

    cache = mount.WB_CACHE / "callwarden-alm" / mount.expert_version()
    (cache / ".orphaned_at").write_text("1796002965763", encoding="utf-8")
    assert mount.main(["--check", "--host", "expert"]) == 0
    # apply 也不应删除宿主标记。
    assert mount.main(["--apply", "--host", "expert"]) == 0
    assert (cache / ".orphaned_at").is_file()


def test_uninstall_then_reapply_full_cycle(tmp_path, monkeypatch):
    """卸载必须让落点回到全缺（含注册表），再 apply 能完整恢复。"""
    _isolate(tmp_path, monkeypatch)
    assert mount.main(["--apply", "--host", "expert"]) == 0
    assert mount.main(["--check", "--host", "expert"]) == 0

    assert mount.main(["--uninstall", "--host", "expert"]) == 0
    assert not (mount.WB_MARKET / "callwarden-alm").exists()
    assert not (mount.WB_CACHE / "callwarden-alm").exists()
    assert not mount.MARKET_MANIFEST.exists()
    assert mount.main(["--check", "--host", "expert"]) == 2

    # 幂等：重复卸载不报错。
    assert mount.main(["--uninstall", "--host", "expert"]) == 0

    # 重装后三处全 OK。
    assert mount.main(["--apply", "--host", "expert"]) == 0
    assert mount.main(["--check", "--host", "expert"]) == 0


def test_host_consumed_settings_is_not_drift_when_cache_intact(tmp_path, monkeypatch):
    """宿主认领后消费 market 的 settings.json，cache 完好 => 不算漂移。"""
    _isolate(tmp_path, monkeypatch)
    assert mount.main(["--apply", "--host", "expert"]) == 0
    market = mount.WB_MARKET / "callwarden-alm"
    (market / "settings.json").unlink()

    # cache 副本完好：check 应放行。
    assert mount.main(["--check", "--host", "expert"]) == 0
    problems = mount.diff(mount._expert_plan(), market)
    assert "缺失 settings.json" in problems  # 原始 diff 仍报
    assert mount._host_consumed_settings(
        "workbuddy-market/callwarden-alm", problems, mount._expert_plan()
    ) == []  # 过滤后放行


def test_consumed_settings_still_drift_if_cache_missing_or_tampered(tmp_path, monkeypatch):
    """cache 副本没了或被改 => 不能放行，必须报漂移。"""
    _isolate(tmp_path, monkeypatch)
    assert mount.main(["--apply", "--host", "expert"]) == 0
    market = mount.WB_MARKET / "callwarden-alm"
    cache_settings = mount.WB_CACHE / "callwarden-alm" / mount.expert_version() / "settings.json"
    (market / "settings.json").unlink()

    # 场景1：cache 副本也删了 -> 报漂移。
    cache_settings.unlink()
    assert mount.main(["--check", "--host", "expert"]) == 2

    # 场景2：cache 副本被篡改 -> 也报漂移。
    cache_settings.write_text('{"agent": "wrong-lead"}', encoding="utf-8")
    assert mount.main(["--check", "--host", "expert"]) == 2


def test_uninstall_keeps_other_experts_and_rejects_apply(tmp_path, monkeypatch):
    """卸载只移本包；--uninstall 与 --apply 互斥。"""
    _isolate(tmp_path, monkeypatch)
    assert mount.main(["--apply", "--host", "expert"]) == 0
    data = json.loads(mount.MARKET_MANIFEST.read_text(encoding="utf-8"))
    data["plugins"].append({"name": "other-expert", "source": "./plugins/other-expert", "version": "2.0"})
    mount.MARKET_MANIFEST.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    assert mount.main(["--uninstall", "--host", "expert"]) == 0
    after = json.loads(mount.MARKET_MANIFEST.read_text(encoding="utf-8"))
    assert [p["name"] for p in after["plugins"]] == ["other-expert"]
    assert mount.marketplace_diff()  # 本包未注册 -> 报漂移

    assert mount.main(["--uninstall", "--apply", "--host", "expert"]) == 64


def test_uninstall_preserves_all_expert_artifacts_when_a_cache_is_in_use(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    assert mount.main(["--apply", "--host", "expert"]) == 0
    marker = mount.WB_CACHE / mount.EXPERT_NAME / "older-version" / ".in_use" / "123"
    marker.parent.mkdir(parents=True)
    marker.write_bytes(b"active")
    registry = mount.MARKET_MANIFEST.read_bytes()

    assert mount.main(["--uninstall", "--host", "expert"]) == 2
    assert (mount.WB_MARKET / mount.EXPERT_NAME / "settings.json").is_file()
    assert (mount.WB_CACHE / mount.EXPERT_NAME / mount.expert_version() / "settings.json").is_file()
    assert marker.read_bytes() == b"active"
    assert mount.MARKET_MANIFEST.read_bytes() == registry

    marker.unlink()
    assert mount.main(["--uninstall", "--host", "expert"]) == 0


@pytest.mark.parametrize("has_entry", [False, True])
def test_uninstall_preserves_user_registry_metadata_when_no_plugins_remain(
    tmp_path, monkeypatch, has_entry
):
    _isolate(tmp_path, monkeypatch)
    user_registry = {
        "name": mount.WB_MARKETPLACE.name,
        "description": "My expert registry",
        "metadata": {"owner": "user"},
        "plugins": [mount._marketplace_entry()] if has_entry else [],
    }
    mount.MARKET_MANIFEST.parent.mkdir(parents=True)
    mount.MARKET_MANIFEST.write_text(json.dumps(user_registry), encoding="utf-8")
    original = mount.MARKET_MANIFEST.read_bytes()

    assert mount.main(["--uninstall", "--host", "expert"]) == 0
    if has_entry:
        assert json.loads(mount.MARKET_MANIFEST.read_bytes()) == {**user_registry, "plugins": []}
    else:
        assert mount.MARKET_MANIFEST.read_bytes() == original
