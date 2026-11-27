# 构建 DeepTutor 控制台。版本号只写在一处：deeptutor_controller.py 的 VERSION。
param(
    [string]$Dist = "dist",
    [string]$Work = "build"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$python = "D:\DeepTutor\venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) { $python = "python" }

& $python "$root\scripts\make_version_info.py"
if ($LASTEXITCODE -ne 0) { throw "生成 version_info.txt 失败" }

& $python -m PyInstaller --noconfirm --clean --onefile --windowed `
    --name "DeepTutor 控制台" `
    --icon "$root\assets\deeptutor.ico" `
    --add-data "$root\assets\deeptutor.ico;." `
    --collect-all customtkinter `
    --collect-submodules pystray `
    --hidden-import pystray._win32 `
    --version-file "$root\version_info.txt" `
    --distpath "$root\$Dist" --workpath "$root\$Work" --specpath "$root" `
    "$root\deeptutor_controller.py"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller 失败" }

$exe = Join-Path $root "$Dist\DeepTutor 控制台.exe"
$item = Get-Item -LiteralPath $exe
"built : {0}" -f $exe
"size  : {0} bytes" -f $item.Length
"ver   : {0}" -f $item.VersionInfo.FileVersion
"sha256: {0}" -f (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash
