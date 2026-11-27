# DeepTutor 控制台

一只给 [DeepTutor](https://github.com/DeepTutor) 用的托盘控制台：一个窗口看清后端、网页、Ollama 和手机访问地址，右键托盘图标弹出状态卡片。

当前版本：**2.6.0**（Windows 10/11）

## 现在有什么

- **三盏灯**：后端 8001、网页 3782、Ollama（版本 + 模型数）；手机地址自动分辨 Tailscale / 局域网，并在日志里写明来源。
- **一键启停**：只结束本次由控制台启动的进程，你自己开的 Ollama 不会被误杀。
- **手机访问**：二维码（局域网 / Tailscale）、复制地址、防火墙放行按钮。
- **托盘**：左键显示窗口；右键弹自绘状态卡片（四行彩色状态 + 五个动作），停止和退出要连点两次确认；关闭按钮收进托盘而不是退出。
- **卡片明细**：点卡片里的状态行展开明细（Ollama 模型名、本机与手机地址），点任意一行即复制；再点一次收起，卡片按光标位置重新贴边。
- **开机自启**：勾选写 `HKCU\...\CurrentVersion\Run`，取消即删；勾选状态直接读注册表，不另存配置，所以两个入口不会对不上。
- **日志落盘**：`D:\DeepTutor\logs\controller-YYYYMMDD.log`，写不进自动回退到 `%LOCALAPPDATA%\DeepTutor\logs` 并在界面提示一次。
- **单实例**：命名互斥体，重复打开只提示「控制台已经在运行了」。
- **版本可见**：窗口标题、托盘卡片右上角、exe 属性三处一致。

## 运行要求

| 项 | 默认 | 可改 |
| --- | --- | --- |
| DeepTutor 安装目录 | `D:\DeepTutor`（含 `venv`） | `DEEPTUTOR_APP_DIR` |
| DeepTutor 数据 | `E:\DeepTutorData` | `DEEPTUTOR_HOME` |
| Ollama 模型 | `E:\OllamaModels` | `OLLAMA_MODELS` |

从源码运行：

```powershell
D:\DeepTutor\venv\Scripts\python.exe deeptutor_controller.py
```

## 目录

```
deeptutor_controller.py   全部界面与逻辑（单文件，约 1230 行）
assets/deeptutor.ico      图标（打包进 exe）
scripts/build.ps1         构建：生成 version_info → PyInstaller → 打印 SHA256
scripts/make_version_info.py  从 VERSION 生成 version_info.txt
tests/                    pytest 用例（卡片、托盘、环境、日志、互斥体、自启、明细、状态块、发版一致性）共 57 个
```

## 开发

```powershell
pip install -r requirements-dev.txt
python -m pytest -q                       # 57 个用例，约 0.2 秒
powershell -ExecutionPolicy Bypass -File scripts\build.ps1
```

版本号只改 `deeptutor_controller.py` 里的 `VERSION`；`version_info.txt` 由脚本生成（已 gitignore），`--version`、卡片角标、exe 属性都读它。`tests/test_release.py` 会检查 README 与 CHANGELOG 是否写了当前版本，漏写就红。

## 发布

1. 改 `VERSION` 和 `CHANGELOG.md`；
2. `python -m pytest -q`；
3. `powershell -ExecutionPolicy Bypass -File scripts\build.ps1`；
4. 打 tag、建 Release；上传时用 ASCII 文件名（如 `DeepTutorConsole-2.4.0.exe`），中文文件名会被 GitHub 改成 `DeepTutor.exe`。构建脚本会打印大小与 SHA256。

## 已知限制

- 150% 缩放下卡片是 450 物理像素宽，比 cc-switch 窄；没有二级面板，也不显示用量。
- 未做开机自启开关（`HKCU\Software\Microsoft\Windows\CurrentVersion\Run` 手工加即可）。
- exe 未签名，Windows 首次运行可能提示「未知发布者」。
