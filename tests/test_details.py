"""卡片明细：手机地址优先级、没启动时的提示、剪贴板里放什么。"""
import deeptutor_controller as dt


def test_phone_lines_put_tailscale_first_and_skip_blanks():
    assert dt.phone_lines("100.82.37.3", ["192.168.1.5", ""], web_port=3782) == [
        "http://100.82.37.3:3782", "http://192.168.1.5:3782"]


def test_phone_lines_without_tailscale_use_lan_only():
    assert dt.phone_lines(None, ["10.0.0.2"], web_port=3782) == ["http://10.0.0.2:3782"]


def test_detail_lines_when_everything_is_up():
    lines = dt.detail_lines(backend=True, models=["qwen3:8b", "bge-m3"], ts_ip="100.82.37.3",
                            lan=["192.168.1.5"], api_port=8001, web_port=3782)
    assert lines["后端"] == ["http://127.0.0.1:8001"]
    assert lines["网页"] == ["http://127.0.0.1:3782", "http://100.82.37.3:3782",
                          "http://192.168.1.5:3782"]
    assert lines["Ollama"] == ["qwen3:8b", "bge-m3"]
    assert lines["手机"][0] == "http://100.82.37.3:3782"


def test_detail_lines_while_nothing_runs():
    lines = dt.detail_lines(backend=False, models=[], ts_ip=None, lan=[],
                            api_port=8001, web_port=3782)
    assert lines["后端"] == ["后端没在运行", "启动后地址：http://127.0.0.1:8001"]
    assert lines["Ollama"] == ["没有模型"]
    assert lines["手机"] == ["还没有可用地址"]
    assert lines["网页"] == ["http://127.0.0.1:3782"]


def test_detail_lines_always_cover_the_four_rows():
    lines = dt.detail_lines(backend=True, models=[], ts_ip=None, lan=[], api_port=8001, web_port=3782)
    assert set(lines) == {"后端", "网页", "Ollama", "手机"}
    assert all(isinstance(v, list) and v for v in lines.values())
