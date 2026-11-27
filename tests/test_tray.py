"""托盘：右键钩子只拦右键，别的消息必须原样转交。"""
from types import SimpleNamespace

import pytest

import deeptutor_controller as dt
from deeptutor_controller import Tray

win32 = pytest.importorskip("pystray._win32").win32


class FakeApp:
    def __init__(self):
        self.posted = []
        self.cards = []

    def post(self, action):
        self.posted.append(action)

    def _on_tray_card(self, x, y):
        self.cards.append((x, y))


def make_tray():
    app = FakeApp()
    tray = Tray(app)
    seen = []

    def original(wparam, lparam):
        seen.append((wparam, lparam))
        return 7

    tray._icon = SimpleNamespace(_message_handlers={win32.WM_NOTIFY: original})
    return tray, app, seen


def test_right_click_is_intercepted_and_posted():
    tray, app, seen = make_tray()
    assert tray._hook_right_click() is True
    hooked = tray._icon._message_handlers[win32.WM_NOTIFY]
    assert hooked(0, win32.WM_RBUTTONUP) == 0
    assert seen == []                       # 不再走 TrackPopupMenuEx
    assert len(app.posted) == 1
    app.posted[0]()                          # 主线程执行那一步
    assert len(app.cards) == 1
    assert isinstance(app.cards[0][0], int)


def test_other_messages_fall_through():
    tray, app, seen = make_tray()
    tray._hook_right_click()
    hooked = tray._icon._message_handlers[win32.WM_NOTIFY]
    assert hooked(0, win32.WM_LBUTTONUP) == 7
    assert seen == [(0, win32.WM_LBUTTONUP)]
    assert app.posted == []


def test_hook_refuses_without_icon():
    tray = Tray(FakeApp())
    assert tray._hook_right_click() is False


def test_hook_refuses_when_dispatch_table_is_unknown():
    tray = Tray(FakeApp())
    tray._icon = SimpleNamespace(_message_handlers={})
    assert tray._hook_right_click() is False


def test_wrap_posts_action_for_tray_thread():
    tray = Tray(FakeApp())
    calls = []
    handler = tray._wrap(lambda: calls.append("done"))
    handler(None, None)
    assert tray._app.posted and calls == []


def test_update_keeps_rows_and_stop_is_idempotent():
    tray, _app, _seen = make_tray()
    tray.update(["a", "b"])
    assert tray._rows == ["a", "b"]
    assert tray.running() is False
    tray.stop()
    assert tray._icon is None
    tray.stop()
