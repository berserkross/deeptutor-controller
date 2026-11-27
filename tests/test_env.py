"""启动环境：与 launch-deeptutor.ps1 必须同一套变量。"""
import os
import re

import deeptutor_controller as dt


def test_env_matches_launch_script():
    env = dt._env()
    assert env["DEEPTUTOR_HOME"] == str(dt.HOME_DIR)
    assert env["OLLAMA_MODELS"] == str(dt.OLLAMA_MODELS)
    assert env["OLLAMA_MAX_LOADED_MODELS"] == "1"
    assert env["OLLAMA_GPU_OVERHEAD"] == "1288490189"
    assert env["PYTHONUTF8"] == "1"
    assert env["DOCLING_CACHE_DIR"] == str(dt.HOME_DIR / "docling")


def test_env_does_not_leak_into_os_environ():
    before = dict(os.environ)
    dt._env()
    assert os.environ == before


def test_paths_hang_off_app_dir():
    assert dt.ICON == dt.APP_DIR / "icons" / "deeptutor.ico"
    assert dt.VENV == dt.APP_DIR / "venv"
    assert dt.LOG_DIR == dt.APP_DIR / "logs"


def test_version_is_semver():
    assert re.fullmatch(r"\d+\.\d+\.\d+", dt.VERSION)
