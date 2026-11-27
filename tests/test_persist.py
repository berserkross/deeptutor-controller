"""日志落盘：主目录写不进必须回退，且只提醒一次。"""
from types import SimpleNamespace

import deeptutor_controller as dt
from deeptutor_controller import TutorApp


class FakeLog:
    def __init__(self):
        self.text = []
        self.state = "normal"

    def configure(self, **kwargs):
        self.state = kwargs.get("state", self.state)

    def insert(self, _where, text):
        self.text.append(text)

    def see(self, _where):
        pass


def make_app(log_dir):
    return SimpleNamespace(_log_dir=log_dir, _log_error="", _log_warned=False, log=FakeLog())


def test_persist_writes_into_log_dir(tmp_path):
    app = make_app(tmp_path)
    TutorApp._persist(app, "[12:00:00] 控制台 v2.4.0 已启动")
    logs = list(tmp_path.glob("controller-*.log"))
    assert len(logs) == 1
    assert "控制台 v2.4.0 已启动" in logs[0].read_text(encoding="utf-8")
    assert app.log.text == []
    assert app._log_error == ""


def test_persist_falls_back_when_primary_is_unwritable(tmp_path, monkeypatch):
    blocker = tmp_path / "blocker"
    blocker.write_text("占位", encoding="utf-8")          # 用它当目录的父级，mkdir 必失败
    fallback = tmp_path / "fallback"
    monkeypatch.setattr(dt, "LOG_FALLBACK", fallback)
    app = make_app(blocker / "logs")

    TutorApp._persist(app, "[12:00:00] 回退一次")

    assert app._log_dir == fallback
    assert "回退一次" in next(fallback.glob("controller-*.log")).read_text(encoding="utf-8")
    assert app.log.text == []


def test_persist_warns_only_once_when_everywhere_fails(tmp_path, monkeypatch):
    blocker = tmp_path / "blocker2"
    blocker.write_text("占位", encoding="utf-8")
    monkeypatch.setattr(dt, "LOG_FALLBACK", blocker / "logs")
    app = make_app(blocker / "logs")

    TutorApp._persist(app, "[12:00:00] 第一次")
    TutorApp._persist(app, "[12:00:01] 第二次")

    assert app._log_error and "PermissionError" not in app._log_error
    assert app._log_warned is True
    warnings = [t for t in app.log.text if "日志写不进" in t]
    assert len(warnings) == 1
