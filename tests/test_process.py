"""进程与地址探测：只验解析，不真的开 PowerShell。"""
import deeptutor_controller as dt


def test_pids_by_name_parses_ids(monkeypatch):
    calls = []

    def fake_ps(command, timeout=20):
        calls.append(command)
        return "1234\r\n5678\r\n\r\n"

    monkeypatch.setattr(dt, "_ps", fake_ps)
    assert dt.pids_by_name("ollama", "ollama app") == {1234, 5678}
    assert "Get-Process 'ollama','ollama app'" in calls[0]


def test_pids_by_name_without_names_skips_powershell(monkeypatch):
    def boom(*_a, **_k):
        raise AssertionError("空名字不该调 PowerShell")

    monkeypatch.setattr(dt, "_ps", boom)
    assert dt.pids_by_name() == set()


def test_pids_on_port_ignores_error_text(monkeypatch):
    monkeypatch.setattr(dt, "_ps", lambda *a, **k: "ERR 拒绝访问")
    assert dt.pids_on_port(8001) == []


def test_pids_on_port_parses_listeners(monkeypatch):
    monkeypatch.setattr(dt, "_ps", lambda *a, **k: "20776\r\n41968\r\n")
    assert dt.pids_on_port(8001) == [20776, 41968]


def test_tailscale_ip_reads_first_ipv4(monkeypatch):
    monkeypatch.setattr(dt, "_ps", lambda *a, **k: "100.82.37.3\r\n")
    assert dt.tailscale_ip() == "100.82.37.3"


def test_tailscale_ip_none_when_logged_out(monkeypatch):
    monkeypatch.setattr(dt, "_ps",
                        lambda *a, **k: "no current Tailscale IPs; state: NoState\n")
    assert dt.tailscale_ip() is None
