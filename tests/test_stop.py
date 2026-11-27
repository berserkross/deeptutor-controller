# -*- coding: utf-8 -*-
"""停止 DeepTutor：认准 home、按端口收工，不按「谁启动的」放行。"""
import re

import deeptutor_controller as dt


class StubApp:
    def __init__(self, owned=(), owns_ollama=False):
        self._owned = set(owned)
        self._owns_ollama = owns_ollama
        self.lines = []
        self.posts = 0

    def logline(self, msg):
        self.lines.append(msg)

    def post(self, fn):
        self.posts += 1

    def refresh(self):
        pass


class Run:
    def __init__(self, out=b""):
        self.stdout = out
        self.stderr = b""


def wire(monkeypatch, *, ports, out=b"", ollama_pids=()):
    """把子进程/端口/PowerShell 调用换成记录器。"""
    cmds = []
    calls = []

    def fake_run(argv, **kwargs):
        calls.append(argv)
        return Run(out)

    monkeypatch.setattr(dt.subprocess, "run", fake_run)
    monkeypatch.setattr(dt, "pids_on_port", lambda port: list(ports.get(port, [])))
    monkeypatch.setattr(dt, "port_open", lambda port: False)
    monkeypatch.setattr(dt, "pids_by_name", lambda *names: set(ollama_pids))
    monkeypatch.setattr(dt, "_ps", lambda cmd: cmds.append(cmd))
    return cmds, calls


def targets(cmds):
    pids = set()
    for cmd in cmds:
        assert "Stop-Process -Id" in cmd
        pids.update(re.search(r"-Id ([0-9,]+)", cmd).group(1).split(","))
    return pids


def test_stop_kills_whatever_holds_the_ports(monkeypatch):
    app = StubApp()                       # 控制台没启动过任何东西
    cmds, _ = wire(monkeypatch, ports={8001: [49292], 3782: [36520]})
    dt.TutorApp._stop(app)
    assert targets(cmds) == {"49292", "36520"}
    assert "已结束占用端口 8001 的进程 PID 49292" in app.lines
    assert "已结束占用端口 3782 的进程 PID 36520" in app.lines
    assert app.lines[-1] == "已停止 DeepTutor，端口已释放。"


def test_stop_tells_the_cli_which_home(monkeypatch):
    app = StubApp()
    _, calls = wire(monkeypatch, ports={})
    dt.TutorApp._stop(app)
    assert calls[0][1] == "stop"
    assert calls[0][-2:] == ["--home", str(dt.HOME_DIR)]


def test_stop_logs_what_deeptutor_stop_said(monkeypatch):
    app = StubApp()
    said = "当前没有后台 DeepTutor launcher 在运行。".encode("gbk")
    wire(monkeypatch, ports={}, out=said)
    dt.TutorApp._stop(app)
    assert "deeptutor stop：当前没有后台 DeepTutor launcher 在运行。" in app.lines


def test_stop_leaves_foreign_ollama_alone(monkeypatch):
    app = StubApp(owned={333}, owns_ollama=False)
    cmds, _ = wire(monkeypatch, ports={8001: [111]}, ollama_pids={333})
    dt.TutorApp._stop(app)
    assert targets(cmds) == {"111"}
    assert "Ollama 不是本次启动的，保持原样。" in app.lines


def test_stop_kills_the_ollama_it_started(monkeypatch):
    app = StubApp(owned={333}, owns_ollama=True)
    cmds, _ = wire(monkeypatch, ports={}, ollama_pids={333})
    dt.TutorApp._stop(app)
    assert targets(cmds) == {"333"}
    assert any("已停止本次启动的 Ollama" in line for line in app.lines)


def test_stop_reports_ports_that_survive(monkeypatch):
    app = StubApp()
    wire(monkeypatch, ports={8001: [111]})
    monkeypatch.setattr(dt, "port_open", lambda port: port == 8001)
    dt.TutorApp._stop(app)
    assert "端口仍被占用：[8001]（权限不足或进程还没退出，稍后点「刷新状态」再看）" in app.lines


def test_decode_output_falls_back_to_gbk():
    assert dt.decode_output("已经是文本") == "已经是文本"
    assert dt.decode_output("后台启动中".encode("gbk")) == "后台启动中"
    assert dt.decode_output(b"plain ascii") == "plain ascii"
