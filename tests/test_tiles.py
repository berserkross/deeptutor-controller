"""主窗口四块状态瓦片的文案（纯函数，不建窗口）。"""
from deeptutor_controller import STATUS_TITLES, boot_line, status_tiles

UP = dict(backend=True, frontend=True, oll="0.40.4", models=["qwen3:8b", "bge-m3"],
          ts_ip="100.82.37.3", lan=["192.168.1.7"], api_pids=[1234], web_pids=[5678],
          api_port=8001, web_port=3782)
DOWN = dict(backend=False, frontend=False, oll=None, models=[], ts_ip=None, lan=[],
            api_pids=[], web_pids=[], api_port=8001, web_port=3782)


def test_keys_match_titles():
    assert tuple(status_tiles(**UP)) == STATUS_TITLES


def test_everything_up():
    tiles = status_tiles(**UP)
    assert tiles["后端"][:2] == ("就绪", "PID 1234 · 端口 8001")
    assert tiles["网页"][:2] == ("可访问", "PID 5678 · 端口 3782")
    assert tiles["Ollama"][0] == "0.40.4"
    assert tiles["Ollama"][1] == "2 个模型 · qwen3:8b、bge-m3"
    assert tiles["手机"] == ("100.82.37.3", "局域网 192.168.1.7", "ok")


def test_everything_down_uses_listening_wording():
    tiles = status_tiles(**DOWN)
    assert tiles["后端"] == ("未启动", "端口 8001 · 没在跑", "off")
    assert tiles["网页"] == ("未启动", "端口 3782 · 没在跑", "off")
    assert tiles["Ollama"] == ("未运行", "启动 DeepTutor 时会自动拉起", "off")
    assert tiles["手机"] == ("未检测到", "开 Tailscale 或连同一个 Wi-Fi", "off")


def test_many_models_are_trimmed():
    tiles = status_tiles(**{**UP, "models": ["a", "b", "c", "d"]})
    assert tiles["Ollama"][1] == "4 个模型 · a、b 等"


def test_lan_only_phone():
    tiles = status_tiles(**{**UP, "ts_ip": None})
    assert tiles["手机"][0] == "192.168.1.7"
    assert "未检测到 Tailscale" in tiles["手机"][1]


def test_tailscale_without_lan():
    tiles = status_tiles(**{**UP, "lan": []})
    assert tiles["手机"] == ("100.82.37.3", "Tailscale 直连", "ok")


def test_ollama_installed_without_models():
    tiles = status_tiles(**{**UP, "models": []})
    assert tiles["Ollama"][1] == "已装但没有模型"


def test_boot_line_before_first_start():
    assert "还没从控制台启动过" in boot_line(None)


def test_boot_line_reports_each_stage():
    line = boot_line({"at": "03:21:22", "total": 18.4, "ollama": 4.2, "api": 12.3, "web": 18.4})
    assert line.startswith("上次启动 03:21:22 · 共 18.4 秒")
    assert "Ollama 4.2 s" in line and "后端 12.3 s" in line and "网页 18.4 s" in line


def test_boot_line_skips_ollama_when_it_was_already_running():
    line = boot_line({"at": "03:21:22", "total": 6.0, "ollama": 0.0, "api": 5.0, "web": 6.0})
    assert "Ollama" not in line


def test_boot_line_tolerates_missing_fields():
    assert "共 0.0 秒" in boot_line({"at": "10:00:00"})

def test_window_origin_stays_on_screen():
    from deeptutor_controller import window_origin
    # 1080p 逻辑屏幕：760x940 放得下，居中即可，但垂直不要超过 40
    assert window_origin((760, 940), (1536, 864)) == (388, 0)
    assert window_origin((760, 940), (1920, 1080)) == (580, 40)
    # 屏幕比窗口还小：贴左上，别给负数坐标
    assert window_origin((760, 940), (700, 800)) == (0, 0)
