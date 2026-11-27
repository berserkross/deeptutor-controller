"""发版一致性：版本号一处定义，文档和 version_info 都得跟上。"""
import sys
from pathlib import Path

import deeptutor_controller as dt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import make_version_info  # noqa: E402


def test_version_info_matches_version():
    text = make_version_info.render(dt.VERSION)
    major, minor, patch = dt.VERSION.split(".")
    assert f"filevers=({major},{minor},{patch},0)" in text
    assert f"'FileVersion', '{dt.VERSION}.0'" in text
    assert "'OriginalFilename', 'DeepTutor 控制台.exe'" in text


def test_readme_and_changelog_name_the_current_version():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert dt.VERSION in readme
    assert f"## [{dt.VERSION}]" in changelog


def test_exe_is_built_with_the_repo_icon():
    assert (ROOT / "assets" / "deeptutor.ico").is_file()
