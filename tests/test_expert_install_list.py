"""按账号「已安装专家」清单守卫。

marketplace.json 只让专家「可发现」，真正决定专家中心是否显示的是
``~/.workbuddy/experts/custom/<uid>/experts.json``。此前 mount.py 只投影文件
+ 写注册表，不写这份按账号清单：跨账号切过去看不到专家，而 ``--check`` 仍报
OK（假绿）。这里钉死 apply/check/uninstall 三处同步、多账号隔离、不误伤
他人条目，以及宿主未登录时不制造假红。
"""

import json

import pytest

from tools import mount

UID_A = "uid-a"
UID_B = "uid-b"


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    """把专家落点和账号快照全部指向临时目录，避免触碰真实 ~/.workbuddy。"""
    monkeypatch.setattr(mount, "WB_MARKET", tmp_path / "market" / "plugins")
    monkeypatch.setattr(mount, "WB_CACHE", tmp_path / "cache")
    monkeypatch.setattr(mount, "WB_MARKETPLACE", mount.WB_MARKET.parent)
    monkeypatch.setattr(mount, "MARKET_MANIFEST", mount.WB_MARKETPLACE / ".codebuddy-plugin" / "marketplace.json")
    monkeypatch.setattr(mount, "WB_EXPERTS_ROOT", tmp_path / "experts" / "custom")
    monkeypatch.setattr(mount, "WB_ACCOUNT_SNAPSHOT", tmp_path / "storage" / "skeleton" / "account-snapshot.json")
    return tmp_path


def _login(uid=UID_A):
    mount.WB_ACCOUNT_SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    mount.WB_ACCOUNT_SNAPSHOT.write_text(
        json.dumps({"primary": {"uid": uid}}), encoding="utf-8"
    )


def _write_list(uid, entries):
    path = mount.install_list_path(uid)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def _list(uid):
    return json.loads(mount.install_list_path(uid).read_text(encoding="utf-8"))


def test_apply_installs_for_active_account_and_check_passes(isolated):
    """apply 必须同时写文件、注册表和当前账号清单，否则 check 仍报缺失。"""
    _login()

    assert mount.main(["--check", "--host", "expert"]) == 2
    assert any("未安装" in p for p in mount.install_list_diff(UID_A))

    assert mount.main(["--apply", "--host", "expert"]) == 0
    assert _list(UID_A) == [mount.EXPERT_NAME]
    assert mount.main(["--check", "--host", "expert"]) == 0


def test_check_detects_missing_entry_when_files_and_registry_ok(isolated):
    """假绿回归：文件与注册表都 OK、但账号清单被清空 -> check 必须报漂移。"""
    _login()
    assert mount.main(["--apply", "--host", "expert"]) == 0
    assert mount.marketplace_diff() == []

    _write_list(UID_A, [])
    assert mount.main(["--check", "--host", "expert"]) == 2
    assert mount.marketplace_diff() == []  # 证明只缺账号清单这一层
    assert any("缺少" in p for p in mount.install_list_diff(UID_A))

    assert mount.main(["--apply", "--host", "expert"]) == 0
    assert mount.main(["--check", "--host", "expert"]) == 0


def test_apply_preserves_other_experts_and_other_accounts(isolated):
    """只 upsert 当前账号的本包条目；他人专家和其他 uid 目录不能被覆盖。"""
    _login(UID_A)
    _write_list(UID_A, ["other-expert"])
    _write_list(UID_B, ["other-b"])

    assert mount.main(["--apply", "--host", "expert"]) == 0
    assert _list(UID_A) == ["other-expert", mount.EXPERT_NAME]
    assert _list(UID_B) == ["other-b"]

    # 幂等：重复 apply 不产生重复条目。
    assert mount.main(["--apply", "--host", "expert"]) == 0
    assert _list(UID_A) == ["other-expert", mount.EXPERT_NAME]


def test_uninstall_removes_only_this_expert_from_active_account(isolated):
    """卸载只移本包；其他专家条目和其他账号清单保留。"""
    _login(UID_A)
    _write_list(UID_A, ["other-expert", mount.EXPERT_NAME])
    _write_list(UID_B, [mount.EXPERT_NAME])
    assert mount.main(["--apply", "--host", "expert"]) == 0

    assert mount.main(["--uninstall", "--host", "expert"]) == 0
    assert _list(UID_A) == ["other-expert"]
    assert _list(UID_B) == [mount.EXPERT_NAME]


def test_uninstall_is_idempotent_when_list_absent(isolated):
    _login()
    assert mount.main(["--uninstall", "--host", "expert"]) == 0
    assert not mount.install_list_path(UID_A).exists()


def test_no_login_skips_install_list_target(isolated):
    """宿主未登录 / CI 没有 WorkBuddy 时跳过该落点，不制造假红，也不乱建目录。"""
    assert mount.active_workbuddy_uid() is None
    assert mount.main(["--check", "--host", "expert"]) == 2  # 仅文件缺失
    assert mount.main(["--apply", "--host", "expert"]) == 0
    assert not mount.WB_EXPERTS_ROOT.exists()
    assert mount.main(["--check", "--host", "expert"]) == 0


@pytest.mark.parametrize("bad", ['{"experts": []}', '["callwarden-alm", 42]'])
def test_malformed_list_fails_closed(isolated, bad):
    """清单格式异常时 fail closed：不能覆盖用户数据，也不能假装安装成功。"""
    _login()
    path = _write_list(UID_A, [])
    path.write_text(bad, encoding="utf-8")
    original = path.read_bytes()

    assert mount.main(["--apply", "--host", "expert"]) == 2
    assert path.read_bytes() == original
