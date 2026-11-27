"""从 deeptutor_controller.py 的 VERSION 生成 version_info.txt。

版本号只有一个源头：模块里的 VERSION。构建前跑一次，CI 用 --check 校验两者一致。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "deeptutor_controller.py"
OUT = ROOT / "version_info.txt"

TEMPLATE = """VSVersionInfo(
  ffi=FixedFileInfo(filevers=({major},{minor},{patch},0), prodvers=({major},{minor},{patch},0), mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0,0)),
  kids=[
    StringFileInfo([
      StringTable('080404B0', [
        StringStruct('CompanyName', 'DeepTutor'),
        StringStruct('FileDescription', 'DeepTutor 控制台'),
        StringStruct('FileVersion', '{version}.0'),
        StringStruct('InternalName', 'deeptutor_controller'),
        StringStruct('OriginalFilename', 'DeepTutor 控制台.exe'),
        StringStruct('ProductName', 'DeepTutor'),
        StringStruct('ProductVersion', '{version}.0')
      ])
    ]),
    VarFileInfo([VarStruct('Translation', [2052, 1200])])
  ]
)
"""


def read_version() -> str:
    match = re.search(r'^VERSION = "(\d+\.\d+\.\d+)"', SRC.read_text(encoding="utf-8"), re.M)
    if not match:
        raise SystemExit("deeptutor_controller.py 里找不到 VERSION")
    return match.group(1)


def render(version: str) -> str:
    major, minor, patch = (int(part) for part in version.split("."))
    return TEMPLATE.format(major=major, minor=minor, patch=patch, version=version)


def main(argv: list[str]) -> int:
    text = render(read_version())
    if "--check" in argv:
        current = OUT.read_text(encoding="utf-8") if OUT.is_file() else ""
        if current.strip() != text.strip():
            print("version_info.txt 与 VERSION 不一致，跑一次 scripts/make_version_info.py")
            return 1
        print("version_info.txt OK")
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.name} for {read_version()}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
