"""单实例：同名互斥体只允许一个持有者。"""
import uuid

import pytest

import deeptutor_controller as dt

windows_only = pytest.mark.skipif(not hasattr(dt.ctypes, "windll"), reason="Windows only")


@windows_only
def test_second_instance_is_rejected():
    name = "Local\\DeepTutorController-test-" + uuid.uuid4().hex
    assert dt._acquire_single_instance(name) is True
    assert dt._acquire_single_instance(name) is False
