"""开机自启：注册表就是事实源，这里用临时键把它跑一遍。"""
import sys
import uuid
import winreg

import pytest

import deeptutor_controller as dt


@pytest.fixture()
def key_path():
    path = f"Software\\DeepTutorController-test-{uuid.uuid4().hex}"
    yield path
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)
    except FileNotFoundError:
        pass
    except OSError:
        pass


def test_off_write_on_round_trip(key_path):
    target = '"C:\\Apps\\DeepTutor 控制台.exe"'
    assert dt.autostart_read(target, key_path=key_path) == "off"
    assert dt.autostart_write(target, key_path=key_path) == ""
    assert dt.autostart_read(target, key_path=key_path) == "on"


def test_other_program_is_reported_not_mistaken_for_ours(key_path):
    dt.autostart_write('"C:\\Old\\DeepTutor 控制台.exe"', key_path=key_path)
    assert dt.autostart_read('"C:\\New\\DeepTutor 控制台.exe"', key_path=key_path) == "other"


def test_compare_ignores_case_and_spaces(key_path):
    dt.autostart_write('  "C:\\Apps\\DEEPTUTOR.EXE"  ', key_path=key_path)
    assert dt.autostart_read('"c:\\apps\\deeptutor.exe"', key_path=key_path) == "on"


def test_remove_is_idempotent(key_path):
    dt.autostart_write('"C:\\Apps\\x.exe"', key_path=key_path)
    assert dt.autostart_remove(key_path=key_path) == ""
    assert dt.autostart_read('"C:\\Apps\\x.exe"', key_path=key_path) == "off"
    assert dt.autostart_remove(key_path=key_path) == ""


def test_write_failure_returns_reason(monkeypatch):
    def boom(*_args, **_kwargs):
        raise PermissionError(5, "拒绝访问。")

    monkeypatch.setattr(dt.winreg, "CreateKeyEx", boom)
    assert "拒绝访问" in dt.autostart_write('"C:\\Apps\\x.exe"')


def test_target_only_exists_for_packaged_build(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert dt.autostart_target() == ""
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert dt.autostart_target() == f'"{sys.executable}"'
