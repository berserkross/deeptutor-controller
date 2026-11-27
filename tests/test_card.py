"""卡片定位与两击确认：都是纯函数，不建窗口。"""
import pytest

import deeptutor_controller as dt
from deeptutor_controller import RepeatConfirm, Row, card_position


@pytest.mark.parametrize("cursor,size,work,gap,align,expected", [
    ((1000, 800), (300, 200), (0, 0, 1920, 1040), 8, 18, (718, 592)),      # 默认：贴光标上方、右缘内缩 18
    ((1910, 800), (300, 200), (0, 0, 1920, 1040), 8, 18, (1620, 592)),     # 右边夹回工作区
    ((10, 800), (300, 200), (0, 0, 1920, 1040), 8, 18, (0, 592)),          # 左边夹回工作区
    ((1000, 50), (300, 200), (0, 0, 1920, 1040), 8, 18, (718, 0)),         # 顶边夹回
    ((1000, 1200), (300, 200), (0, 0, 1920, 1040), 8, 18, (718, 840)),     # 底边夹回（任务栏上方）
    ((-1000, 800), (300, 200), (-1920, 0, 0, 1040), 8, 18, (-1282, 592)),  # 副屏在主屏左侧（负坐标照样夹）
    ((500, 500), (200, 100), (0, 0, 1000, 1000), 0, 0, (300, 400)),        # gap/align 归零
])
def test_card_position(cursor, size, work, gap, align, expected):
    assert card_position(cursor, size, work, gap=gap, align=align) == expected


def test_card_position_degenerate_work_area_stays_visible():
    assert card_position((500, 500), (300, 200), (0, 0, 0, 0)) == (0, 0)


def test_row_is_frozen_and_tones_match_palette():
    row = Row("后端", "就绪 · 8001", "ok")
    with pytest.raises(Exception):
        row.text = "改不了"        # frozen dataclass
    assert set(dt.TONE_COLORS) == {"ok", "off"}
    assert set(dt.TONE_TEXT) == {"ok", "off"}


def test_press_twice_confirms_then_rearms():
    confirm = RepeatConfirm("退出", "再点一次确认退出")
    assert confirm.press(10.0) is False
    assert confirm.text(10.0) == "再点一次确认退出"
    assert confirm.press(11.0) is True
    assert confirm.text(11.0) == "退出"
    assert confirm.press(11.0) is False          # 确认后自动复原，不会连击两次就退出


def test_arm_expires_after_window():
    confirm = RepeatConfirm("退出", "再点一次确认退出", window=2.0)
    confirm.press(10.0)
    assert confirm.armed(12.0) is True
    assert confirm.armed(12.01) is False
    assert confirm.text(12.01) == "退出"
    assert confirm.press(12.01) is False          # 过期后这一击只重新上膛


def test_reset_clears_arm():
    confirm = RepeatConfirm("退出", "再点一次确认退出")
    confirm.press(1.0)
    confirm.reset()
    assert confirm.armed(1.0) is False
    assert confirm.text(1.0) == "退出"
