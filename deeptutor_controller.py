"""DeepTutor 控制台 - DeepTutor 桌面图形界面 (customtkinter · 暖橘深色主题)

与 DeepTutor 网页界面同一设计语言（暖色深底 + 品牌橘），科技感、轻量感。
功能：
  一键启动（自动拉起 Ollama + DeepTutor + 打开浏览器）、一键停止（含释放 Ollama）、
  打开网页 / 打开数据目录、复制本机与手机地址、窗口内二维码（Tailscale / 局域网）、
  放行防火墙（手机访问）、实时状态（后端 8001 / 前端 3782 / Ollama 模型）。
"""
from __future__ import annotations

import ctypes
import json
import os
import queue
import re
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
import urllib.request
import winreg
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping, Sequence
from tkinter import font as tkfont
from tkinter import messagebox

import customtkinter as ctk
from PIL import Image

# ---------------- 路径与环境 ----------------
APP_DIR = Path(os.environ.get("DEEPTUTOR_APP_DIR") or r"D:\DeepTutor")
VENV = APP_DIR / "venv"
DEEPTUTOR_EXE = VENV / "Scripts" / "deeptutor.exe"
HOME_DIR = Path(os.environ.get("DEEPTUTOR_HOME") or r"E:\DeepTutorData")
OLLAMA_MODELS = Path(os.environ.get("OLLAMA_MODELS") or r"E:\OllamaModels")
ICON = APP_DIR / "icons" / "deeptutor.ico"
OLLAMA_APP = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama app.exe"

VERSION = "2.6.1"
LOG_DIR = APP_DIR / "logs"
LOG_FALLBACK = Path(os.environ.get("LOCALAPPDATA") or str(APP_DIR)) / "DeepTutor" / "logs"
MUTEX_NAME = "Local\\DeepTutorController"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "DeepTutorController"
_MUTEXES: list[int] = []

WEB = "http://127.0.0.1:3782"
API = "http://127.0.0.1:8001"
PORT_WEB = 3782
PORT_API = 8001
FIREWALL_RULE = "DeepTutor Web 3782"

# ---------------- 主题（DeepTutor 暖橘） ----------------
ACCENT = "#FF7A1A"        # DeepTutor 品牌橘
ACCENT_HOVER = "#FF8C3D"
ACCENT_DARK = "#D9610D"
BG = "#14100C"            # 窗口底色（暖深）
CARD = "#1E1813"          # 卡片
CARD2 = "#2A211A"         # 次级
BORDER = "#33281D"
TEXT = "#F3ECE3"
DIM = "#A2937F"
FAINT = "#6E6053"
GREEN = "#43A46F"
RED = "#E2553C"
RED_DARK = "#B9402C"
WHITE_PANEL = "#FFFFFF"

FONT = "Microsoft YaHei UI"
MONO = "Consolas"


def _font(size: int, bold: bool = False) -> ctk.CTkFont:
    return ctk.CTkFont(family=FONT, size=size, weight="bold" if bold else "normal")


def _mono(size: int) -> ctk.CTkFont:
    return ctk.CTkFont(family=MONO, size=size)


def _env() -> dict[str, str]:
    """与 launch-deeptutor.ps1 同一套变量：换入口不换运行时。"""
    env = dict(os.environ)
    env["DEEPTUTOR_HOME"] = str(HOME_DIR)
    env["OLLAMA_MODELS"] = str(OLLAMA_MODELS)
    env["OLLAMA_MAX_LOADED_MODELS"] = "1"
    env["OLLAMA_GPU_OVERHEAD"] = "1288490189"
    env["PYTHONUTF8"] = "1"
    env["DOCLING_CACHE_DIR"] = str(HOME_DIR / "docling")
    return env


# ---------------- 网络/进程辅助 ----------------
def http_ok(url: str, timeout: float = 1.5) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return 200 <= r.status < 400
    except Exception:  # noqa: BLE001
        return False


def api_ready() -> bool:
    try:
        with urllib.request.urlopen(API + "/health/ready", timeout=1.5) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
            return data.get("status") == "ready"
    except Exception:  # noqa: BLE001
        return False


def ollama_version() -> str | None:
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/version", timeout=1.5) as r:
            return str(json.loads(r.read().decode("utf-8", "replace")).get("version") or "")
    except Exception:  # noqa: BLE001
        return None


def ollama_models() -> list[str]:
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=2.0) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
        return [m.get("name", "") for m in data.get("models", []) if m.get("name")]
    except Exception:  # noqa: BLE001
        return []


def port_open(port: int, timeout: float = 0.4) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False


def _ps(command: str, timeout: int = 20) -> str:
    try:
        out = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            creationflags=0x08000000, timeout=timeout,
        )
        return (out.stdout or "") + (out.stderr or "")
    except Exception as exc:  # noqa: BLE001
        return f"ERR {exc}"


def pids_on_port(port: int) -> list[int]:
    out = _ps(f"Get-NetTCPConnection -LocalPort {port} -State Listen -ErrorAction SilentlyContinue | "
              f"Select-Object -ExpandProperty OwningProcess -Unique")
    return [int(x) for x in re.findall(r"\b\d{2,8}\b", out)]


def decode_output(raw: bytes | str) -> str:
    """DeepTutor CLI 在中文 Windows 上按 GBK 写管道，先按 UTF-8 试，再退回 GBK。"""
    if isinstance(raw, str):
        return raw
    for enc in ("utf-8", "gbk"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def pids_by_name(*names: str) -> set[int]:
    if not names:
        return set()
    listed = ",".join("'%s'" % n for n in names)
    out = _ps(f"Get-Process {listed} -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id")
    return {int(x) for x in re.findall(r"\b\d+\b", out)}


def tailscale_ip() -> str | None:
    out = _ps("& 'C:\\Program Files\\Tailscale\\tailscale.exe' ip -4")
    m = re.search(r"(\d+\.\d+\.\d+\.\d+)", out)
    return m.group(1) if m else None


def lan_ips() -> list[str]:
    ips: list[str] = []
    out = _ps(
        "Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -match '^(10|192\\.168|172\\.(1[6-9]|2\\d|3[01]))\\.' -and $_.IPAddress -notmatch '^100\\.' } | "
        "Select-Object -ExpandProperty IPAddress -Unique"
    )
    for ip in re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", out):
        if ip not in ips and not ip.startswith("127."):
            ips.append(ip)
    return ips


def firewall_ok() -> bool:
    return FIREWALL_RULE in _ps(f'netsh advfirewall firewall show rule name="{FIREWALL_RULE}"')


# ---------------- 开机自启（注册表 Run 键） ----------------
def autostart_target() -> str:
    """写进注册表的值。打包版就是 exe 自己；源码运行时没有稳定路径，返回空串。"""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    return ""


def autostart_read(target: str, *, key_path: str = RUN_KEY, name: str = RUN_NAME) -> str:
    """'on' 已指向 target / 'other' 指向别的程序 / 'off' 没配 / 'error: …'。"""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            value, _kind = winreg.QueryValueEx(key, name)
    except FileNotFoundError:
        return "off"
    except OSError as exc:
        return f"error: {exc}"
    return "on" if str(value).strip().lower() == target.strip().lower() else "other"


def autostart_write(target: str, *, key_path: str = RUN_KEY, name: str = RUN_NAME) -> str:
    """写进去，成功返回空串，失败返回原因。"""
    try:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, target)
    except OSError as exc:
        return str(exc)
    return ""


def autostart_remove(*, key_path: str = RUN_KEY, name: str = RUN_NAME) -> str:
    """没有这一项也算成功。"""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, name)
    except FileNotFoundError:
        return ""
    except OSError as exc:
        return str(exc)
    return ""


# ---------------- 卡片明细 ----------------
def phone_lines(ts_ip: str | None, lan: Sequence[str], *, web_port: int) -> list[str]:
    """手机能打开的地址：Tailscale 优先，其次局域网。"""
    urls = [f"http://{ts_ip}:{web_port}"] if ts_ip else []
    return urls + [f"http://{ip}:{web_port}" for ip in lan if ip]


def detail_lines(*, backend: bool, models: Sequence[str], ts_ip: str | None,
                 lan: Sequence[str], api_port: int, web_port: int) -> dict[str, list[str]]:
    """卡片里点一行展开的明细：每一行点下去都是复制，省得再来一个弹窗。"""
    phones = phone_lines(ts_ip, lan, web_port=web_port)
    return {
        "后端": ([f"http://127.0.0.1:{api_port}"] if backend
                 else ["后端没在运行", f"启动后地址：http://127.0.0.1:{api_port}"]),
        "网页": [f"http://127.0.0.1:{web_port}"] + phones,
        "Ollama": list(models) or ["没有模型"],
        "手机": phones or ["还没有可用地址"],
    }


# ---------------- 主窗口状态块 ----------------
STATUS_TITLES = ("后端", "网页", "Ollama", "手机")


def status_tiles(*, backend: bool, frontend: bool, oll: str | None,
                 models: Sequence[str], ts_ip: str | None, lan: Sequence[str],
                 api_pids: Sequence[int], web_pids: Sequence[int],
                 api_port: int, web_port: int) -> dict[str, tuple[str, str, str]]:
    """主窗口四个状态块：(大字, 副行, 语气)。语气沿用托盘的 ok/off。

    大字只回答「通不通」，细节放副行——和 cc-switch 那种卡片一样，扫一眼够用。
    """
    def pid_text(values: Sequence[int]) -> str:
        return "PID " + "、".join(str(v) for v in values) if values else ""

    lan_first = next((ip for ip in lan if ip), "")
    if ts_ip:
        phone, phone_sub = ts_ip, (f"局域网 {lan_first}" if lan_first else "Tailscale 直连")
    elif lan_first:
        phone, phone_sub = lan_first, "局域网 · 未检测到 Tailscale"
    else:
        phone, phone_sub = "未检测到", "开 Tailscale 或连同一个 Wi-Fi"

    shown = "、".join(models[:2]) + (" 等" if len(models) > 2 else "")
    if backend:
        back_sub = f"{pid_text(api_pids)} · 端口 {api_port}".strip(" ·")
    else:
        back_sub = f"端口 {api_port} · 没在跑"
    web_sub = (f"{pid_text(web_pids)} · 端口 {web_port}".strip(" ·") if frontend
               else f"端口 {web_port} · 没在跑")
    return {
        "后端": ("就绪" if backend else "未启动", back_sub, "ok" if backend else "off"),
        "网页": ("可访问" if frontend else "未启动", web_sub, "ok" if frontend else "off"),
        "Ollama": (oll or "未运行",
                   (f"{len(models)} 个模型 · {shown}" if models
                    else ("已装但没有模型" if oll else "启动 DeepTutor 时会自动拉起")),
                   "ok" if oll else "off"),
        "手机": (phone, phone_sub, "ok" if (ts_ip or lan_first) else "off"),
    }


def boot_line(boot: Mapping[str, object] | None) -> str:
    """底栏那行启动耗时；没启动过就直说，别显示 0.0 秒假装很快。"""
    if not boot:
        return "本次还没从控制台启动过 · 启动一次后这里显示各阶段耗时"
    steps = []
    if float(boot.get("ollama") or 0) >= 0.1:
        steps.append(f"Ollama {float(boot['ollama']):.1f} s")
    steps.append(f"后端 {float(boot.get('api') or 0):.1f} s")
    steps.append(f"网页 {float(boot.get('web') or 0):.1f} s")
    return (f"上次启动 {boot.get('at')} · 共 {float(boot.get('total') or 0):.1f} 秒"
            f"（{' · '.join(steps)}）")


def make_qr(url: str):
    import qrcode

    qr = qrcode.QRCode(border=2, box_size=7)
    qr.add_data(url)
    qr.make(fit=True)
    return qr.make_image(fill_color="black", back_color="white").get_image()


def logo_image() -> Image.Image | None:
    candidates = [Path(getattr(sys, "_MEIPASS", "")) / "deeptutor.ico", ICON]
    for ico in candidates:
        try:
            if ico.is_file():
                img = Image.open(ico)
                sizes = list(img.info.get("sizes") or [])
                if sizes:
                    idx = max(range(len(sizes)), key=lambda i: sizes[i][0] * sizes[i][1])
                    img.seek(idx)
                return img.convert("RGBA")
        except Exception:  # noqa: BLE001
            continue
    return None


# ---------------- 托盘卡片：系统菜单给不了的东西 ----------------
# 状态灯：绿=正常，灰=没开（正常停机不算报警，所以用暗灰不用红）
TONE_COLORS = {"ok": GREEN, "off": FAINT}
TONE_TEXT = {"ok": TEXT, "off": FAINT}

TrayAction = tuple[str, Callable[[], object], bool]      # (文案, 动作, 是否破坏性)


@dataclass(frozen=True)
class Row:
    label: str      # 「后端」「网页」「Ollama」「手机」
    text: str
    tone: str       # ok / off


def card_position(cursor: tuple[int, int], size: tuple[int, int],
                  work: tuple[int, int, int, int], *,
                  gap: int = 8, align: int = 18) -> tuple[int, int]:
    """卡片贴光标上方、右缘对着图标，再按监视器工作区夹住。

    work 是 (left, top, right, bottom)，right/bottom 不含；用工作区而不是屏幕，
    任务栏在左、在上、竖屏都不会把卡片塞到栏下面。
    """
    width, height = size
    left, top, right, bottom = work
    cx, cy = cursor
    x = min(max(cx - width + align, left), max(left, right - width))
    y = min(max(cy - height - gap, top), max(top, bottom - height))
    return int(x), int(y)


def work_area(cursor: tuple[int, int]) -> tuple[int, int, int, int]:
    """光标所在那块屏幕的工作区（已去掉任务栏）；问不到返回空矩形。"""
    try:
        user32 = ctypes.windll.user32          # type: ignore[attr-defined]

        class _Point(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        class _Rect(ctypes.Structure):
            _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                        ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

        class _Info(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_ulong), ("rcMonitor", _Rect),
                        ("rcWork", _Rect), ("dwFlags", ctypes.c_ulong)]

        monitor = user32.MonitorFromPoint(_Point(*cursor), 2)      # 2 = NEAREST
        info = _Info()
        info.cbSize = ctypes.sizeof(_Info)
        if monitor and user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            area = info.rcWork
            return int(area.left), int(area.top), int(area.right), int(area.bottom)
    except Exception:          # noqa: BLE001  非 Windows 或 user32 不可用
        pass
    return 0, 0, 0, 0


class RepeatConfirm:
    """破坏性动作的两击确认：第一击改成「再点一次确认」，窗口过后自己复原。"""

    def __init__(self, label: str, confirm_label: str, *, window: float = 2.0) -> None:
        self.label = label
        self.confirm_label = confirm_label
        self.window = float(window)
        self._armed_at: float | None = None

    def armed(self, now: float) -> bool:
        return self._armed_at is not None and now - self._armed_at <= self.window

    def text(self, now: float) -> str:
        return self.confirm_label if self.armed(now) else self.label

    def press(self, now: float) -> bool:
        """True = 这一击算确认；False = 只是把按钮上膛。"""
        if self.armed(now):
            self._armed_at = None
            return True
        self._armed_at = now
        return False

    def reset(self) -> None:
        self._armed_at = None


# ---------------- 托盘 ----------------
class Tray:
    """pystray 托盘：右键状态菜单，左键显示窗口。起不来只返回原因，不影响主窗口。"""

    def __init__(self, app: "TutorApp") -> None:
        self._app = app
        self._icon = None
        self._thread: threading.Thread | None = None
        self._rows = ["DeepTutor 控制台", "状态未读取", "", ""]
        self._right_click = getattr(app, "_on_tray_card", None)
        self.error = ""

    def start(self) -> tuple[bool, str | None]:
        try:
            import pystray
        except Exception as exc:  # noqa: BLE001
            self.error = f"{type(exc).__name__}: {exc}"
            return False, self.error
        try:
            image = logo_image() or Image.new("RGBA", (32, 32), (240, 138, 61, 255))
            menu = pystray.Menu(
                pystray.MenuItem(lambda i: f"DeepTutor 控制台 v{VERSION}", None, enabled=False),
                pystray.MenuItem(lambda i: self._rows[0], None, enabled=False),
                pystray.MenuItem(lambda i: self._rows[1], None, enabled=False),
                pystray.MenuItem(lambda i: self._rows[2], None, enabled=False),
                pystray.MenuItem(lambda i: self._rows[3], None, enabled=False),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("显示主窗口", self._wrap(self._app.on_show), default=True),
                pystray.MenuItem("打开网页", self._wrap(lambda: self._app._open(WEB))),
                pystray.MenuItem("复制手机访问地址", self._wrap(self._app.on_copy_phone)),
                pystray.MenuItem("停止 DeepTutor", self._wrap(self._app.on_stop)),
                pystray.MenuItem("退出", self._wrap(self._app.on_quit)),
            )
            self._icon = pystray.Icon("deeptutor", image, f"DeepTutor 控制台 v{VERSION}", menu)
            self._hook_right_click()
            self._thread = threading.Thread(target=self._run_icon, daemon=True, name="dt-tray")
            self._thread.start()
            return True, None
        except Exception as exc:  # noqa: BLE001
            self.error = f"{type(exc).__name__}: {exc}"
            self._icon = None
            return False, self.error

    def _hook_right_click(self) -> bool:
        """把托盘右键从系统菜单换成自绘卡片；接不上就保持原生菜单。

        pystray 没开放右键钩子，只能改它的消息分发表：`WM_NOTIFY` 分发表里
        原本是 `_on_notify`（右键调 `TrackPopupMenuEx`）。这里只拦右键，
        左键仍交给原处理（= 点图标执行第一项「显示主窗口」）。
        """
        if self._right_click is None or self._icon is None:
            return False
        try:
            from pystray._win32 import win32 as tray_win32
            handlers = self._icon._message_handlers          # noqa: SLF001
            notify = handlers[tray_win32.WM_NOTIFY]
        except Exception:          # noqa: BLE001  别的后端或别版本：不猜内部结构
            return False

        def hooked(wparam, lparam):
            if lparam != tray_win32.WM_RBUTTONUP:
                return notify(wparam, lparam)
            point = wintypes.POINT()
            try:
                tray_win32.GetCursorPos(ctypes.byref(point))
                where = (int(point.x), int(point.y))
            except Exception:      # noqa: BLE001  问不到光标：让界面用默认位置
                where = (0, 0)
            try:
                self._app.post(lambda: self._right_click(*where))
            except Exception:      # noqa: BLE001  托盘线程不能因为界面状态而崩
                pass
            return 0

        handlers[tray_win32.WM_NOTIFY] = hooked
        return True

    def _run_icon(self) -> None:
        try:
            self._icon.run()
        except Exception as exc:  # noqa: BLE001
            self.error = f"{type(exc).__name__}: {exc}"
            self._icon = None
            self._app.post(lambda: self._app.on_tray_lost(self.error))

    def _wrap(self, action):
        def handler(icon=None, item=None) -> None:
            self._app.post(action)
        return handler

    def update(self, rows: list[str]) -> None:
        self._rows = rows
        if self._icon is not None:
            try:
                self._icon.update_menu()
            except Exception:  # noqa: BLE001
                pass

    def running(self) -> bool:
        return self._icon is not None and bool(getattr(self._icon, "visible", False))

    def stop(self) -> None:
        if self._icon is not None:
            try:
                self._icon.stop()
            except Exception:  # noqa: BLE001
                pass
            self._icon = None


class TrayCard(ctk.CTkToplevel):
    """贴在托盘图标旁的卡片。弹出即快照：它不自己轮询状态，要新数据就重开一张。"""

    WIDTH = 300
    ROW_H = 22          # 手绘行高：ctk 控件的默认高度会把卡片撑成一片空白
    ACTION_H = 28

    def __init__(self, master, *, rows: Sequence[Row], actions: Sequence[TrayAction],
                 version: str = "", on_close=None,
                 details: Mapping[str, Sequence[str]] | None = None) -> None:
        super().__init__(master)
        self.withdraw()
        # CTk 只缩放自己的控件和窗口尺寸，手绘的 tk 控件不归它管，所以这里自己乘一遍；
        # 不乘的话卡片会被撑成 1.5 倍空白（150% 缩放的实测结果）。
        self._scale = float(ctk.ScalingTracker.get_window_scaling(self) or 1.0)
        self.overrideredirect(True)
        self.configure(fg_color=BORDER)
        self._on_close = on_close
        self._closed = False
        self._poll_job = None
        self._had_focus = False          # 从来没拿到过前台（前台锁）就别按失焦关掉
        self._other_fg = 0               # 弹出前的前台窗口：它变了就说明用户去点了别处
        self._pressed = False
        self._labels: dict[str, tk.Label] = {}
        self._handlers: dict[str, Callable[[], object]] = {}
        self._confirms: dict[str, RepeatConfirm] = {}
        self._details = {str(k): list(v) for k, v in (details or {}).items()}
        self._anchors: dict[str, tk.Frame] = {}
        self._carets: dict[str, tk.Label] = {}
        self._open_label: str | None = None
        self._detail_frame: tk.Frame | None = None
        self._anchor: tuple[int, int] | None = None   # 光标位置：展开明细后要按它重新定位
        self.card = ctk.CTkFrame(self, fg_color=CARD, corner_radius=12)
        self.card.pack(fill="both", expand=True, padx=1, pady=1)
        self._build(list(rows), list(actions), version)
        self.bind("<Escape>", lambda _event: self.close())
        self.bind("<Button-1>", self._on_root_click)

    # ---- 画 ----------------------------------------------------------
    def _px(self, value: float) -> int:
        return int(round(value * self._scale))

    def _font(self, size: int, weight: str = "normal") -> tkfont.Font:
        # size 传负数 = 像素高度
        return tkfont.Font(family=FONT, size=-self._px(size), weight=weight)

    def _build(self, rows: list[Row], actions: list[TrayAction], version: str) -> None:
        pad = self._px(12)
        head = tk.Frame(self.card, bg=CARD)
        head.pack(fill="x", padx=pad, pady=(self._px(10), self._px(6)))
        tk.Label(head, text="DeepTutor 控制台", bg=CARD, fg=TEXT,
                 font=self._font(13, "bold")).pack(side="left")
        if version:
            tk.Label(head, text=version, bg=CARD, fg=FAINT,
                     font=self._font(9)).pack(side="right")

        for row in rows:
            self._add_row(row, pad)

        tk.Frame(self.card, height=1, bg=BORDER).pack(
            fill="x", padx=pad, pady=(self._px(6), self._px(5)))
        for index, (label, action, danger) in enumerate(actions):
            last = index == len(actions) - 1
            self._add_action(label, action, danger, pad=pad, last=last)

    def _add_row(self, row: Row, pad: int) -> None:
        line = tk.Frame(self.card, bg=CARD, height=self._px(self.ROW_H), cursor="hand2")
        line.pack(fill="x", padx=pad)
        line.pack_propagate(False)
        dot = tk.Label(line, text="●", width=2, anchor="w", bg=CARD,
                       fg=TONE_COLORS.get(row.tone, FAINT), font=self._font(8))
        dot.pack(side="left")
        name = tk.Label(line, text=row.label, width=6, anchor="w", bg=CARD,
                        fg=FAINT, font=self._font(10))
        name.pack(side="left")
        body = tk.Label(line, text=row.text, anchor="w", bg=CARD,
                        fg=TONE_TEXT.get(row.tone, TEXT), font=self._font(10))
        body.pack(side="left", fill="x", expand=True)
        if not (self._details.get(row.label) or []):
            return
        caret = tk.Label(line, text="▸", width=2, anchor="e", bg=CARD,
                         fg=FAINT, font=self._font(9), cursor="hand2")
        caret.pack(side="right")
        self._anchors[row.label] = line
        self._carets[row.label] = caret
        for widget in (line, dot, name, body, caret):
            widget.bind("<Button-1>", lambda _event, key=row.label: self._toggle_detail(key))

    def _toggle_detail(self, label: str) -> None:
        """点状态行展开/收起明细：卡片是一次性快照，明细只做原始文本，点了就复制。"""
        if self._closed:
            return
        if self._open_label == label:
            self._drop_detail()
            self._place()
            return
        self._drop_detail()
        anchor = self._anchors.get(label)
        lines = self._details.get(label) or []
        if anchor is None or not lines:
            return
        frame = tk.Frame(self.card, bg=CARD)
        for text in lines:
            item = tk.Label(frame, text=text, anchor="w", justify="left", bg=CARD, fg=DIM,
                            font=self._font(9), cursor="hand2",
                            wraplength=self._px(self.WIDTH - 44))
            item.pack(fill="x", padx=(self._px(26), self._px(6)), pady=(0, self._px(1)))
            item.bind("<Button-1>", lambda _event, t=text, w=item: self._copy(t, w))
            item.bind("<Enter>", lambda _event, w=item: w.configure(fg=TEXT))
            item.bind("<Leave>", lambda _event, w=item: w.configure(fg=DIM))
        frame.pack(fill="x", after=anchor)
        self._detail_frame = frame
        self._open_label = label
        caret = self._carets.get(label)
        if caret is not None:
            caret.configure(text="▾")
        self._place()

    def _drop_detail(self) -> None:
        previous, self._open_label = self._open_label, None
        frame, self._detail_frame = self._detail_frame, None
        if frame is not None:
            try:
                frame.destroy()
            except Exception:   # noqa: BLE001  窗口正在销毁时别再补一刀
                pass
        caret = self._carets.get(previous) if previous else None
        if caret is not None:
            try:
                caret.configure(text="▸")
            except Exception:   # noqa: BLE001
                pass

    def _copy(self, text: str, widget: tk.Label) -> None:
        try:
            self.clipboard_clear()
            self.clipboard_append(text)
        except Exception:       # noqa: BLE001  剪贴板被别的程序占着时别把卡片搞崩
            return
        try:
            widget.configure(fg=GREEN)
        except Exception:       # noqa: BLE001
            return

        def restore() -> None:
            try:
                widget.configure(fg=DIM)
            except Exception:   # noqa: BLE001
                pass

        self.after(1200, restore)

    def _screen_area(self) -> tuple[int, int, int, int]:
        if self._anchor is not None:
            area = work_area(self._anchor)
            if area[2] > area[0] and area[3] > area[1]:
                return area
        return (0, 0, self.winfo_screenwidth(), self.winfo_screenheight())

    def _place(self) -> None:
        """按当前内容重算高度与位置：展开明细后卡片会变高，得往上长而不是被裁掉。"""
        if self._closed:
            return
        self.update_idletasks()
        height = self.card.winfo_reqheight() + 2
        if self._anchor is not None:
            x, y = card_position(self._anchor, (self._px(self.WIDTH), height), self._screen_area())
        else:
            x, y = self.winfo_x(), self.winfo_y()
        # geometry 的宽高会被 CTk 再乘一次缩放，所以先除回去
        self.geometry(f"{self.WIDTH}x{max(1, int(round(height / self._scale)))}+{int(x)}+{int(y)}")

    def _add_action(self, label: str, action: Callable[[], object], danger: bool, *,
                    pad: int, last: bool) -> None:
        wrap = tk.Frame(self.card, bg=CARD, height=self._px(self.ACTION_H))
        wrap.pack(fill="x", padx=self._px(4),
                  pady=(self._px(1), max(pad, self._px(6)) if last else self._px(1)))
        wrap.pack_propagate(False)
        text = tk.Label(wrap, text=label, anchor="w", bg=CARD,
                        fg=RED if danger else TEXT, font=self._font(11))
        text.pack(fill="both", expand=True, padx=self._px(10))
        pair = (wrap, text)
        for widget in pair:
            widget.bind("<Enter>", lambda _event, w=pair: self._paint(w, BG))
            widget.bind("<Leave>", lambda _event, w=pair: self._paint(w, CARD))
            widget.bind("<Button-1>", lambda _event, key=label: self._fire(key))
        self._labels[label] = text
        self._handlers[label] = action

    @staticmethod
    def _paint(widgets: tuple[tk.Widget, ...], color: str) -> None:
        for widget in widgets:
            try:
                widget.configure(bg=color)
            except Exception:      # noqa: BLE001  窗口正在销毁时改色失败，不用管
                pass

    def _fire(self, label: str) -> None:
        """跑一个动作：返回 False 表示「还要再点一次」，卡片就先留着。"""
        handler = self._handlers.get(label)
        if handler is None or self._closed:
            return
        if handler() is not False:
            self.close()

    # ---- 弹 / 关 ------------------------------------------------------
    def popup(self, x: int, y: int) -> "TrayCard":
        self.update_idletasks()
        self._other_fg = self._foreground()
        # geometry 的宽高会被 CTk 再乘一次缩放，所以这里先除回去，量到多少就是多少
        height = (self.card.winfo_reqheight() + 2) / self._scale
        self.geometry(f"{self.WIDTH}x{max(1, int(round(height)))}+{int(x)}+{int(y)}")
        try:
            self.attributes("-topmost", True)
            self.deiconify()
            self.lift()
            self.focus_force()
        except Exception:       # noqa: BLE001  托盘场景下窗口管理不该把卡片拖死
            pass
        self._watch_foreground()
        return self

    def popup_near(self, cx: int, cy: int) -> "TrayCard":
        """贴在托盘图标旁边：右缘对着光标、向上展开，落在这块屏幕的工作区里。"""
        self._anchor = (int(cx), int(cy))
        self._place()
        self._other_fg = self._foreground()
        try:
            self.attributes("-topmost", True)
            self.deiconify()
            self.lift()
            self.focus_force()
        except Exception:       # noqa: BLE001  托盘场景下窗口管理不该把卡片拖死
            pass
        self._watch_foreground()
        return self

    def _watch_foreground(self) -> None:
        if self._closed:
            return
        try:
            self._poll_job = self.after(80, self._check_foreground)
        except Exception:        # noqa: BLE001
            self._poll_job = None

    def _check_foreground(self) -> None:
        """两种关闭信号：真的丢过前台，或者外面按下了左键。

        托盘弹出的窗口常常抢不到前台（Windows 前台锁），只靠前台判定会
        一弹出就关；所以没拿到过前台时改看「外面有没有人点鼠标」。
        """
        self._poll_job = None
        if self._closed:
            return
        foreground, mine = self._foreground(), self._root_hwnd()
        if foreground and mine and foreground == mine:
            self._had_focus = True
        elif foreground and self._had_focus:
            self.close()
            return
        elif foreground and self._other_fg and foreground != self._other_fg:
            self.close()          # 用户点了别的窗口（前台变了）
            return
        if self._clicked_outside():
            self.close()
            return
        self._watch_foreground()

    def _clicked_outside(self) -> bool:
        """左键这一帧按在卡片外面 → True（按下沿只算一次）。"""
        try:
            user32 = ctypes.windll.user32      # type: ignore[attr-defined]
            down = bool(user32.GetAsyncKeyState(0x01) & 0x8000)      # VK_LBUTTON
            if not down:
                self._pressed = False
                return False
            if self._pressed:
                return False
            self._pressed = True
            point = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(point))
            rect = wintypes.RECT()
            root = int(user32.GetAncestor(int(self.winfo_id()), 2))   # GA_ROOT
            if not user32.GetWindowRect(root, ctypes.byref(rect)):
                return False
            return not (rect.left <= point.x < rect.right and rect.top <= point.y < rect.bottom)
        except Exception:      # noqa: BLE001  问不到就当没点
            return False

    def _foreground(self) -> int:
        try:
            return int(ctypes.windll.user32.GetForegroundWindow() or 0)   # type: ignore[attr-defined]
        except Exception:      # noqa: BLE001
            return 0

    def _root_hwnd(self) -> int:
        try:
            return int(ctypes.windll.user32.GetAncestor(int(self.winfo_id()), 2))   # GA_ROOT
        except Exception:      # noqa: BLE001
            return 0

    def _on_root_click(self, event) -> None:
        if 0 <= event.x_root - self.winfo_rootx() < self.winfo_width() and \
                0 <= event.y_root - self.winfo_rooty() < self.winfo_height():
            return
        self.close()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._poll_job is not None:
            try:
                self.after_cancel(self._poll_job)
            except Exception:  # noqa: BLE001
                pass
            self._poll_job = None
        callback, self._on_close = self._on_close, None
        try:
            self.destroy()
        except Exception:      # noqa: BLE001
            pass
        if callback is not None:
            try:
                callback()
            except Exception:  # noqa: BLE001
                pass

    @property
    def alive(self) -> bool:
        return not self._closed

    # ---- 两击确认 ----------------------------------------------------
    def arm(self, label: str, confirm_label: str, action: Callable[[], object], *,
            window: float = 2.0) -> None:
        """把某个动作换成两击确认；对不上 label 就什么都不做。"""
        text = self._labels.get(label)
        if text is None:
            return
        confirm = RepeatConfirm(label, confirm_label, window=window)
        self._confirms[label] = confirm

        def handler() -> bool:
            now = time.monotonic()
            if confirm.press(now):
                action()
                return True                    # 确认了：_fire 照常收卡片
            text.configure(text=confirm.text(now))
            self.after(int(window * 1000) + 80, lambda: self._disarm(label))
            return False                       # 只是上膛：卡片留着等第二击

        self._handlers[label] = handler

    def _disarm(self, label: str) -> None:
        confirm = self._confirms.get(label)
        text = self._labels.get(label)
        if confirm is None or text is None or self._closed:
            return
        if not confirm.armed(time.monotonic()):
            text.configure(text=confirm.label)


# ---------------- 主窗口 ----------------
WIN_W, WIN_H = 760, 940
QR_W, QR_EMPTY_H = 252, 34


def window_origin(win: tuple[int, int], screen: tuple[int, int], *, top: int = 40) -> tuple[int, int]:
    """窗口左上角：水平居中，垂直尽量靠上但别越过屏幕（150% 缩放下 940 逻辑高度会超出任务栏）。"""
    w, h = win
    sw, sh = screen
    x = max(0, (sw - w) // 2)
    y = min(max(0, (sh - h) // 2), top)
    return x, y


class TutorApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.title(f"DeepTutor 控制台 {VERSION}")
        self._set_icon()
        self.geometry(f"{WIN_W}x{WIN_H}")
        self.minsize(700, 820)
        self.configure(fg_color=BG)
        self._busy = False
        self._owned: set[int] = set()   # 本次由控制台拉起的进程
        self._owns_ollama = False
        self._log_warned = False
        self._log_error = ""
        self._log_dir = LOG_DIR
        self._qr_photo = None
        self._phones: list[str] = []
        self._details: dict[str, list[str]] = {}
        self._tray: Tray | None = None
        self._tray_card: TrayCard | None = None
        self._rows: list[Row] = []
        self._net_src = ""
        self._boot: dict[str, object] | None = None
        self._posted: queue.Queue = queue.Queue()
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(150, self.refresh)
        self.after(120, self._drain)
        self.logline(f"控制台 v{VERSION} 已启动")
        if self._log_dir != LOG_DIR:
            self.logline(f"主日志目录写不进，日志改到 {self._log_dir}")

    def _on_close(self) -> None:
        self._close_tray_card()
        if self._tray is not None and self._tray.running():
            self.withdraw()
            self.logline("已收进托盘：右键图标出菜单，退出请用菜单里的「退出」。")
            return
        self.clear_qr()
        self.destroy()

    # ---------------- 托盘胶水 ----------------
    def start_tray(self) -> None:
        tray = Tray(self)
        ok, why = tray.start()
        if ok:
            self._tray = tray
            self.after(1500, self._confirm_tray)
        else:
            self._tray = None
            self.logline(f"托盘没起来，继续用主窗口：{why}")

    def _confirm_tray(self) -> None:
        tray = self._tray
        if tray is None:
            return
        if tray.running():
            self.logline("托盘已就绪：右键出菜单，左键显示窗口。")
        else:
            self._tray = None
            self.logline(f"托盘没起来，继续用主窗口：{tray.error or '图标没能在通知区域显示'}")

    def on_tray_lost(self, reason: str) -> None:
        if self._tray is not None:
            self._tray.stop()
            self._tray = None
        if self.state() == "withdrawn":
            self.deiconify()
        self.logline(f"托盘失效，回到主窗口：{reason}")

    def _on_tray_card(self, x: int, y: int) -> None:
        """托盘右键：弹出卡片。做不出来只写日志，主窗口的按钮照常能用。"""
        self._close_tray_card()
        rows = self._rows or [Row("状态", "还没读到", "off")]
        actions: list[TrayAction] = [
            ("显示主窗口", self.on_show, False),
            ("打开网页", lambda: self._open(WEB), False),
            ("复制手机访问地址", self.on_copy_phone, False),
            ("停止 DeepTutor", self.on_stop, True),
            ("退出", self.on_quit, True),
        ]
        try:
            card = TrayCard(self, rows=rows, actions=actions, version=f"v{VERSION}",
                            on_close=self._on_card_closed, details=self._details)
            card.arm("停止 DeepTutor", "再点一次确认停止", self.on_stop)
            card.arm("退出", "再点一次确认退出", self.on_quit)
            card.popup_near(x, y)
            self._tray_card = card
        except Exception as exc:  # noqa: BLE001
            self.logline(f"托盘卡片没弹出来，用主窗口的按钮：{type(exc).__name__}: {exc}")

    def _on_card_closed(self) -> None:
        self._tray_card = None

    def _close_tray_card(self) -> None:
        card, self._tray_card = self._tray_card, None
        if card is not None:
            try:
                card.close()
            except Exception:  # noqa: BLE001
                pass

    def post(self, action) -> None:
        """托盘线程只入队，真正的 Tk 调用在主线程执行。"""
        self._posted.put(action)

    def _drain(self) -> None:
        for _ in range(8):
            try:
                action = self._posted.get_nowait()
            except queue.Empty:
                break
            try:
                action()
            except Exception as exc:  # noqa: BLE001
                self.logline(f"托盘动作失败：{type(exc).__name__}: {exc}")
        self.after(120, self._drain)

    def on_show(self) -> None:
        self.deiconify()
        self.lift()
        self.attributes("-topmost", True)
        self.after(200, lambda: self.attributes("-topmost", False))
        self.focus_force()

    def on_quit(self) -> None:
        self._quit()

    def _quit(self) -> None:
        self._close_tray_card()
        if self._tray is not None:
            self._tray.stop()
            self._tray = None
        self.clear_qr()
        self.destroy()

    def _set_icon(self) -> None:
        for ico in [Path(getattr(sys, "_MEIPASS", "")) / "deeptutor.ico", ICON]:
            try:
                if ico.is_file():
                    self.iconbitmap(default=str(ico))
                    return
            except Exception:  # noqa: BLE001
                pass

    # ---------------- UI ----------------
    def _build(self) -> None:
        head = ctk.CTkFrame(self, fg_color=CARD, corner_radius=14,
                            border_width=1, border_color=BORDER)
        head.pack(fill="x", padx=14, pady=(14, 8))
        logo = logo_image()
        if logo is not None:
            ctk.CTkLabel(head, text="", image=ctk.CTkImage(light_image=logo, dark_image=logo, size=(54, 54))).pack(side="left", padx=(16, 12), pady=12)
        box = ctk.CTkFrame(head, fg_color="transparent")
        box.pack(side="left", pady=10)
        ctk.CTkLabel(box, text="DeepTutor 控制台", font=_font(18, True),
                     text_color=TEXT, anchor="w").pack(anchor="w")
        ctk.CTkLabel(box, text="本地学习助手 · 一键启停 · 手机可访问", font=_font(11),
                     text_color=DIM, anchor="w").pack(anchor="w")

        # 状态卡：四块信息瓦片（大字=通不通，副行=细节），底下一行启动耗时
        card = ctk.CTkFrame(self, fg_color=CARD, corner_radius=14,
                            border_width=1, border_color=BORDER)
        card.pack(fill="x", padx=14, pady=6)
        for col in range(2):
            card.columnconfigure(col, weight=1, uniform="tile")
        self.tiles: dict[str, tuple[ctk.CTkLabel, ctk.CTkLabel]] = {}
        for i, name in enumerate(STATUS_TITLES):
            tile = ctk.CTkFrame(card, fg_color=CARD2, corner_radius=10,
                                border_width=1, border_color=BORDER)
            tile.grid(row=i // 2, column=i % 2, sticky="nsew", padx=6, pady=6)
            ctk.CTkLabel(tile, text=name, font=_font(10), text_color=FAINT,
                         anchor="w").pack(fill="x", padx=12, pady=(10, 0))
            value = ctk.CTkLabel(tile, text="检测中…", font=_font(16, True),
                                 text_color=FAINT, anchor="w")
            value.pack(fill="x", padx=12)
            sub = ctk.CTkLabel(tile, text="", font=_font(10), text_color=DIM, anchor="w",
                               justify="left", wraplength=300)
            sub.pack(fill="x", padx=12, pady=(0, 10))
            self.tiles[name] = (value, sub)
        self.lbl_boot = ctk.CTkLabel(card, text=boot_line(None), font=_font(10),
                                     text_color=FAINT, anchor="w", justify="left")
        self.lbl_boot.grid(row=2, column=0, columnspan=2, sticky="ew", padx=16, pady=(0, 10))

        # 按钮区
        grid = ctk.CTkFrame(self, fg_color="transparent")
        grid.pack(fill="x", padx=14, pady=6)
        for col in range(2):
            grid.columnconfigure(col, weight=1)
        buttons = [
            ("▶  启动 DeepTutor", self.on_start, ACCENT, ACCENT_HOVER, "#FFFFFF", True),
            ("⏹  停止 DeepTutor", self.on_stop, "#4A211A", "#5E2A21", "#FFC9BE", True),
            ("🌐  打开网页", lambda: self._open(WEB), CARD2, "#362A20", TEXT, False),
            ("📂  打开数据目录", lambda: self._open(str(HOME_DIR)), CARD2, "#362A20", TEXT, False),
            ("📋  复制本机地址", self.on_copy_local, CARD2, "#362A20", TEXT, False),
            ("📱  复制手机地址", self.on_copy_phone, CARD2, "#362A20", TEXT, False),
            ("🔳  Tailscale 二维码", self.on_qr_ts, CARD2, "#362A20", TEXT, False),
            ("🔳  局域网 二维码", self.on_qr_lan, CARD2, "#362A20", TEXT, False),
            ("🛡  放行防火墙（手机访问）", self.on_firewall, CARD2, "#362A20", TEXT, False),
            ("🔄  刷新状态", self.refresh, CARD2, "#362A20", TEXT, False),
        ]
        for i, (text, cmd, color, hover, fg, bold) in enumerate(buttons):
            btn = ctk.CTkButton(grid, text=text, command=cmd, fg_color=color,
                                hover_color=hover, text_color=fg,
                                font=_font(12, bool(bold)), height=40, corner_radius=10,
                                cursor="hand2")
            btn.grid(row=i // 2, column=i % 2, sticky="nsew", padx=4, pady=4)

        # 开机自启：状态以注册表为准，不另存配置文件，省得两边对不上
        self.chk_auto = ctk.CTkCheckBox(
            self, text="开机自启：登录 Windows 后自动打开控制台", font=_font(11),
            text_color=DIM, fg_color=ACCENT, hover_color=ACCENT_HOVER,
            checkbox_width=18, checkbox_height=18, corner_radius=6,
            command=self.on_toggle_autostart)
        self.chk_auto.pack(anchor="w", padx=22, pady=(2, 8))

        # 二维码卡
        qr_card = ctk.CTkFrame(self, fg_color=CARD, corner_radius=14,
                               border_width=1, border_color=BORDER)
        qr_card.pack(fill="x", padx=14, pady=6)
        ctk.CTkLabel(qr_card, text="手机地址二维码", font=_font(12, True),
                     text_color=TEXT, anchor="w").pack(fill="x", padx=14, pady=(10, 4))
        # 没出二维码时只留一条提示：252 高的白框会把日志卡挤到窗口外（150% 缩放下窗口本来就紧）
        self.qr_label = ctk.CTkLabel(
            qr_card, text="点「二维码」按钮生成，直接显示在这里；刷新或关闭窗口后自动清除",
            font=_font(11), text_color=DIM, width=QR_W, height=QR_EMPTY_H,
            fg_color=CARD2, corner_radius=10)
        self.qr_label.pack(pady=(2, 12))

        # 日志卡
        log_card = ctk.CTkFrame(self, fg_color=CARD, corner_radius=14,
                                border_width=1, border_color=BORDER)
        log_card.pack(fill="both", expand=True, padx=14, pady=6)
        ctk.CTkLabel(log_card, text="运行日志", font=_font(12, True),
                     text_color=TEXT, anchor="w").pack(fill="x", padx=14, pady=(10, 4))
        self.log = ctk.CTkTextbox(log_card, height=130, fg_color="#0F0B08",
                                  text_color="#D8CCBE", font=_mono(12),
                                  corner_radius=10, border_width=1, border_color=BORDER,
                                  wrap="word", state="disabled")
        self.log.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        # 底栏
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(fill="x", padx=14, pady=(0, 12))
        ctk.CTkLabel(foot, text=f"v{VERSION}  ·  数据：{HOME_DIR}  ·  模型：{OLLAMA_MODELS}",
                     font=_font(10), text_color=FAINT, anchor="w").pack(side="left")
        self._sync_autostart()

        self.update_idletasks()
        x, y = window_origin((WIN_W, WIN_H), (self.winfo_screenwidth(), self.winfo_screenheight()))
        self.geometry(f"{WIN_W}x{WIN_H}+{x}+{y}")

    # ---------------- helpers ----------------
    def logline(self, msg: str) -> None:
        if threading.current_thread() is not threading.main_thread():
            self.post(lambda: self.logline(msg))
            return
        stamp = time.strftime("[%H:%M:%S] ")
        self.log.configure(state="normal")
        self.log.insert("end", stamp + msg + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")
        self._persist(stamp + msg)

    def _persist(self, line: str) -> None:
        r"""界面只是视图，logs\controller-*.log 才是事实。"""
        stamp = time.strftime("%Y-%m-%d ") + line + "\n"
        errors = []
        for folder in (self._log_dir, LOG_FALLBACK):
            try:
                folder.mkdir(parents=True, exist_ok=True)
                with open(folder / (time.strftime("controller-%Y%m%d") + ".log"), "a", encoding="utf-8") as fh:
                    fh.write(stamp)
                self._log_dir = folder
                return
            except OSError as exc:
                errors.append(f"{folder}: {type(exc).__name__}: {exc}")
        self._log_error = " | ".join(errors)
        if not self._log_warned:
            self._log_warned = True
            self.log.configure(state="normal")
            self.log.insert("end", f"日志写不进：{self._log_error}\n")
            self.log.see("end")
            self.log.configure(state="disabled")

    def _thread(self, fn, *args) -> None:
        if self._busy:
            self.logline("上一操作还在进行中，请稍候…")
            return
        self._busy = True
        threading.Thread(target=self._wrap, args=(fn, *args), daemon=True).start()

    def _wrap(self, fn, *args) -> None:
        try:
            fn(*args)
        except Exception as exc:  # noqa: BLE001
            self.post(lambda: self.logline(f"出错：{exc}"))
        finally:
            self._busy = False
            self.post(self.refresh)

    @staticmethod
    def _open(target: str) -> None:
        try:
            os.startfile(target)  # type: ignore[attr-defined]
        except Exception as exc:  # noqa: BLE001
            print(f"open failed: {exc}")

    # ---------------- status ----------------
    def _sync_autostart(self) -> None:
        """勾选状态直接读注册表：注册表是唯一事实源，界面只是视图。"""
        target = autostart_target()
        if not target:
            self.chk_auto.configure(state="disabled",
                                    text="开机自启：打包版才有（源码运行时没有稳定路径）")
            return
        state = autostart_read(target)
        if state == "on":
            self.chk_auto.select()
        elif state == "other":
            self.chk_auto.select()
            self.logline("开机自启现在指向别的程序：取消再勾一次，就会改成当前这份控制台。")
        elif state.startswith("error"):
            self.logline(f"读不到开机自启设置：{state[7:]}")

    def on_toggle_autostart(self) -> None:
        target = autostart_target()
        if not target:
            return
        want = bool(self.chk_auto.get())
        error = autostart_write(target) if want else autostart_remove()
        if error:
            self.chk_auto.deselect() if want else self.chk_auto.select()
            self.logline(f"开机自启没改成：{error}")
            return
        self.logline("开机自启已开启：下次登录 Windows 会自动打开控制台，收进托盘等着。"
                     if want else "开机自启已关闭。")

    def refresh(self) -> None:
        self.clear_qr()
        def work() -> None:
            backend = api_ready()
            frontend = http_ok(WEB) or port_open(PORT_WEB)
            oll = ollama_version()
            models = ollama_models() if oll else []
            ts_ip = tailscale_ip()
            lan = lan_ips()
            ts = ts_ip or "未检测到"
            lans = ", ".join(lan) or "未检测到"
            phones = []
            if ts_ip:
                phones.append(f"http://{ts_ip}:{PORT_WEB}")
            phones += [f"http://{ip}:{PORT_WEB}" for ip in lan]
            api_pids = pids_on_port(PORT_API)
            web_pids = pids_on_port(PORT_WEB)
            self.post(lambda: self._apply_status(backend, frontend, oll, models, ts, lans,
                                                 phones, api_pids, web_pids))
        threading.Thread(target=work, daemon=True).start()

    def _apply_status(self, backend: bool, frontend: bool, oll: str | None,
                      models: list[str], ts: str, lans: str, phones: list[str],
                      api_pids: list[int] | None = None,
                      web_pids: list[int] | None = None) -> None:
        self._phones = phones
        ts_ip = None if ts == "未检测到" else ts
        lan_list = [ip for ip in lans.split(", ") if ip and ip != "未检测到"]
        tiles = status_tiles(backend=backend, frontend=frontend, oll=oll, models=models,
                             ts_ip=ts_ip, lan=lan_list,
                             api_pids=list(api_pids or []), web_pids=list(web_pids or []),
                             api_port=PORT_API, web_port=PORT_WEB)
        for name, (value, sub, tone) in tiles.items():
            big, detail = self.tiles[name]
            big.configure(text=value, text_color=TONE_COLORS.get(tone, FAINT))
            detail.configure(text=sub)
        lan_first = next((ip for ip in lan_list), None)
        if ts_ip and ts_ip != self._net_src:
            self.logline(f"手机地址来源：Tailscale {ts_ip}")
        elif not ts_ip and lan_first and lan_first != self._net_src:
            self.logline(f"手机地址来源：局域网 {lan_first}（未检测到 Tailscale 地址）")
        self._net_src = ts_ip or lan_first or ""
        self._details = detail_lines(
            backend=backend, models=models, ts_ip=ts_ip,
            lan=lan_list,
            api_port=PORT_API, web_port=PORT_WEB)
        self._rows = [
            Row("后端", f"就绪 · {PORT_API}" if backend else f"未启动 · {PORT_API}",
                "ok" if backend else "off"),
            Row("网页", f"可访问 · {PORT_WEB}" if frontend else f"未启动 · {PORT_WEB}",
                "ok" if frontend else "off"),
            Row("Ollama", f"{oll} · {len(models)} 个模型" if oll else "未运行", "ok" if oll else "off"),
            Row("手机", ts_ip or lan_first or "未检测到地址",
                "ok" if (ts_ip or lan_first) else "off"),
        ]
        if self._tray is not None:
            self._tray.update([f"{'●' if row.tone == 'ok' else '○'} {row.label}：{row.text}"
                               for row in self._rows])

    # ---------------- 启动 / 停止 ----------------
    def on_start(self) -> None:
        self._thread(self._start)

    def _start(self) -> None:
        t0 = time.time()
        t_oll = 0.0
        self.logline("检查 Ollama…")
        if not ollama_version():
            self.logline("Ollama 未运行，正在启动…")
            before = pids_by_name("ollama", "ollama_llama_server", "ollama app")
            if OLLAMA_APP.is_file():
                subprocess.Popen([str(OLLAMA_APP)], creationflags=0x08000000,
                                 env=_env(), cwd=str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama"))
            for _ in range(60):
                time.sleep(0.5)
                if ollama_version():
                    break
            self.logline(f"Ollama 就绪（{ollama_version() or '未响应'}）" if ollama_version() else "Ollama 启动超时，请检查托盘图标。")
            self._owns_ollama = True
            self._owned |= pids_by_name("ollama", "ollama_llama_server", "ollama app") - before
        t_oll = time.time() - t0
        if api_ready() and port_open(PORT_WEB):
            self.logline("DeepTutor 已在运行，直接打开网页。")
            self._open(WEB)
            self.post(self.refresh)
            return
        self.logline("启动 DeepTutor（后台模式）…")
        try:
            r = subprocess.run([str(DEEPTUTOR_EXE), "start", "--detach", "--no-browser", "--home", str(HOME_DIR)],
                               capture_output=True, env=_env(), cwd=str(APP_DIR), timeout=240)
            tail = (decode_output(r.stdout or b"") + decode_output(r.stderr or b"")).strip()[-220:]
            if tail:
                self.logline(tail)
        except subprocess.TimeoutExpired:
            self.logline("启动命令超时（可能在后台继续初始化）。")
        for i in range(90):
            time.sleep(1)
            if api_ready():
                break
        if api_ready():
            t_api = time.time() - t0
            self._owned |= {p for port in (PORT_API, PORT_WEB) for p in pids_on_port(port)}
            for _ in range(30):
                if port_open(PORT_WEB):
                    break
                time.sleep(0.5)
            t_web = time.time() - t0
            self._open(WEB)
            self.logline("DeepTutor 已就绪，正在打开网页。")
            self.logline("手机访问：复制手机地址或生成二维码。")
            # 耗时只报这一次：几块瓦片上的「就绪」比这行更快看到，所以报在底栏
            self._boot = {"at": time.strftime("%H:%M:%S"), "total": t_web,
                          "ollama": t_oll, "api": t_api, "web": t_web}
            self.logline(boot_line(self._boot))
            self.post(lambda: self.lbl_boot.configure(text=boot_line(self._boot)))
            self.post(self.refresh)
        else:
            self.logline("后端未就绪：请查看 D:\\DeepTutor\\deeptutor-start.stderr.log 或数据目录日志。")
            self.post(self.refresh)

    def on_stop(self) -> None:
        if not messagebox.askyesno(
                "停止确认",
                "确定停止 DeepTutor 吗？\n（会结束占用 8001/3782 的 DeepTutor 进程；网页将断开；你自己开的 Ollama 不动）"):
            return
        self._thread(self._stop)

    def _stop(self) -> None:
        self.logline("停止 DeepTutor…")
        try:
            res = subprocess.run([str(DEEPTUTOR_EXE), "stop", "--home", str(HOME_DIR)], capture_output=True,
                                 env=_env(), cwd=str(APP_DIR), timeout=90)
            said = (decode_output(res.stdout or b"") or decode_output(res.stderr or b"")).strip().splitlines()
            if said:
                self.logline(f"deeptutor stop：{said[-1]}")
        except Exception as exc:  # noqa: BLE001
            self.logline(f"deeptutor stop 返回：{exc}")
        holding: dict[int, list[int]] = {}
        for port in (PORT_API, PORT_WEB):
            for pid in pids_on_port(port):
                holding.setdefault(pid, []).append(port)
        for pid in sorted(holding):
            ports_txt = "、".join(str(port) for port in holding[pid])
            _ps(f"Stop-Process -Id {pid} -Force -ErrorAction SilentlyContinue")
            self.logline(f"已结束占用端口 {ports_txt} 的进程 PID {pid}")
        if self._owns_ollama:
            doomed = sorted(self._owned & pids_by_name("ollama", "ollama_llama_server", "ollama app"))
            if doomed:
                _ps("Stop-Process -Id " + ",".join(str(p) for p in doomed) + " -Force -ErrorAction SilentlyContinue")
            self.logline("已停止本次启动的 Ollama" + (f"（PID {', '.join(str(p) for p in doomed)}）" if doomed else "（已自行退出）"))
        else:
            self.logline("Ollama 不是本次启动的，保持原样。")
        for _ in range(10):
            time.sleep(0.3)
            if not port_open(PORT_API) and not port_open(PORT_WEB):
                break
        self._owned.clear()
        self._owns_ollama = False
        still = [p for p in (PORT_API, PORT_WEB) if port_open(p)]
        self.logline("已停止 DeepTutor，端口已释放。" if not still
                     else f"端口仍被占用：{still}（权限不足或进程还没退出，稍后点「刷新状态」再看）")
        self.post(self.refresh)

    # ---------------- 地址 / 二维码 / 防火墙 ----------------
    def on_copy_local(self) -> None:
        self.clipboard_clear()
        self.clipboard_append(WEB)
        self.logline("本机地址已复制：" + WEB)

    def on_copy_phone(self) -> None:
        if not self._phones:
            messagebox.showinfo("提示", "未检测到可用的网络地址。")
            return
        self.clipboard_clear()
        self.clipboard_append("\n".join(self._phones))
        self.logline("手机地址已复制：\n  " + "\n  ".join(self._phones))

    def on_qr_ts(self) -> None:
        ts = tailscale_ip()
        if not ts:
            messagebox.showinfo("提示", "未检测到 Tailscale 地址（Tailscale 未登录？）。")
            return
        self._qr(f"http://{ts}:{PORT_WEB}", "Tailscale")

    def on_qr_lan(self) -> None:
        lans = lan_ips()
        if not lans:
            messagebox.showinfo("提示", "未检测到局域网地址。")
            return
        ip = lans[0]
        if len(lans) > 1:
            dialog = ctk.CTkInputDialog(
                text="检测到多个局域网地址，请输入要用的 IP：\n" + "\n".join(lans),
                title="选择地址")
            chosen = dialog.get_input()
            if not chosen:
                return
            ip = chosen.strip()
        self._qr(f"http://{ip}:{PORT_WEB}", "局域网")

    def on_firewall(self) -> None:
        if firewall_ok():
            self.logline("防火墙规则已存在：手机可以直接访问 3782 端口。")
            return
        self.logline("正在提权放行防火墙 3782…（UAC 窗口请点“是”）")
        tmp = Path(os.environ.get("TEMP", ".")) / "deeptutor-fw-allow.ps1"
        tmp.write_text(
            f'netsh advfirewall firewall add rule name="{FIREWALL_RULE}" dir=in '
            f'action=allow protocol=TCP localport={PORT_WEB} profile=private,domain\n',
            encoding="utf-8-sig")
        try:
            subprocess.run(["powershell.exe", "-NoProfile", "-Command",
                            f"Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','{tmp}'"],
                           capture_output=True, timeout=30, creationflags=0x08000000)
        except Exception as exc:  # noqa: BLE001
            self.logline(f"提权失败：{exc}")
        for _ in range(20):
            time.sleep(1)
            if firewall_ok():
                self.logline("防火墙已放行：手机可通过局域网/Tailscale 访问 3782。")
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass
                return
        self.logline("未检测到新规则（可能取消了 UAC 或提权失败）。")

    def _qr(self, url: str, label: str) -> None:
        try:
            img = make_qr(url)
            ctk_img = ctk.CTkImage(light_image=img, dark_image=img, size=(img.width, img.height))
            self._qr_photo = ctk_img
            self.qr_label.configure(image=ctk_img, text="", fg_color=WHITE_PANEL,
                                    width=QR_W, height=QR_W)
            self.logline(f"{label}二维码已显示（{url}），刷新/关闭即清除。")
        except Exception as exc:  # noqa: BLE001
            self.logline(f"二维码生成失败：{exc}")

    def clear_qr(self) -> None:
        self._qr_photo = None
        try:
            self.qr_label.configure(image=None, fg_color=CARD2,
                                    text="点「二维码」按钮生成，直接显示在这里；刷新或关闭窗口后自动清除",
                                    width=QR_W, height=QR_EMPTY_H)
        except Exception:  # noqa: BLE001
            pass


def selftest() -> int:
    app = TutorApp()
    time.sleep(0.9)          # 等启动自动刷新跑完
    app.update()
    app._qr("http://127.0.0.1:3782", "自检")
    app.update()
    ok_qr = app._qr_photo is not None
    app.clear_qr()
    app.update()
    ok_clear = app._qr_photo is None
    card = TrayCard(app, rows=[Row("后端", "就绪 · 8001", "ok"), Row("手机", "10.0.0.2", "ok")],
                    actions=[("退出", lambda: None, True)], version=f"v{VERSION}",
                    details={"后端": ["http://127.0.0.1:8001", "第二行明细"]})
    card.popup(300, 300)
    app.update()
    ok_card = card.winfo_viewable() == 1 and card.winfo_width() >= 250
    hits: list[int] = []
    card.arm("退出", "再点一次确认退出", lambda: hits.append(1))
    card._fire("退出")
    app.update()
    ok_arm = not hits and card.alive
    card._fire("退出")
    app.update()
    ok_arm = ok_arm and hits == [1] and not card.alive
    detail = TrayCard(app, rows=[Row("后端", "就绪 · 8001", "ok")],
                      actions=[("退出", lambda: None, True)], version=f"v{VERSION}",
                      details={"后端": ["http://127.0.0.1:8001", "第二行明细"]})
    detail.popup(300, 300)
    app.update()
    before = detail.winfo_height()
    detail._toggle_detail("后端")
    app.update()
    ok_detail = detail._open_label == "后端" and detail.winfo_height() > before
    detail._toggle_detail("后端")
    app.update()
    ok_detail = ok_detail and detail._open_label is None and detail.winfo_height() == before
    detail.close()
    app.after(200, app.destroy)
    app.mainloop()
    marker = Path(os.environ.get("TEMP", ".")) / "deeptutor-gui-selftest.txt"
    marker.write_text(
        f"OK v{VERSION} {time.strftime('%Y-%m-%d %H:%M:%S')} qr={ok_qr} clear={ok_clear} "
        f"card={ok_card} arm={ok_arm} detail={ok_detail} log_err={app._log_error!r} log_dir={str(app._log_dir)} "
        f"backend={api_ready()} frontend={http_ok(WEB)} ollama={bool(ollama_version())}\n",
        encoding="utf-8")
    if sys.stdout:
        print("SELFTEST OK")
    return 0


def _acquire_single_instance(name: str = MUTEX_NAME) -> bool:
    """命名互斥体：第二个实例直接退出，避免两套按钮抢同一对端口。"""
    handle = ctypes.windll.kernel32.CreateMutexW(None, False, name)
    if not handle:
        return True  # 拿不到互斥体就别拦着用户
    _MUTEXES.append(handle)
    return ctypes.windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


def main() -> int:
    if "--version" in sys.argv:
        print(VERSION)
        return 0
    if "--selftest" in sys.argv:
        return selftest()
    if not _acquire_single_instance():
        messagebox.showinfo("DeepTutor 控制台", "控制台已经在运行了，看看任务栏。")
        return 1
    app = TutorApp()
    app.start_tray()
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
