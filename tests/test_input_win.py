"""input_win 与 hotkey 模块的离线测试（不实际移动鼠标或点击）。"""

from qqsg_qixin import input_win
from qqsg_qixin.hotkey import HotkeyManager


def test_game_window_keyword():
    assert input_win.GAME_WINDOW_KEYWORD == "QQ三国"


def test_window_title_matches_positive():
    title = "QQ三国1.0Beta83Build44 群雄逐鹿 4线"
    assert input_win.window_title_matches(title) is True
    assert input_win.window_title_matches("测试 QQ三国 窗口", keyword="qq三国") is True
    assert input_win.window_title_matches("MyGame", keyword="game") is True


def test_window_title_matches_negative():
    assert input_win.window_title_matches("") is False
    assert input_win.window_title_matches("QQ三国", keyword="") is False
    assert input_win.window_title_matches("记事本 - 无标题") is False
    assert input_win.window_title_matches("QQ三国1.0", keyword="QQ三国2") is False


def test_invalid_hwnd_is_foreground():
    assert input_win.is_foreground(0) is False


def test_invalid_hwnd_bring_to_foreground():
    assert input_win.bring_to_foreground(0) is False


def test_invalid_hwnd_get_window_rect():
    assert input_win.get_window_rect(0) is None


def test_hotkey_manager_start_stop_no_exception():
    manager = HotkeyManager()
    assert manager.hotkey == "<f9>"
    try:
        started = manager.start()
        assert isinstance(started, bool)
    finally:
        manager.stop()
    # 重复停止应安全
    manager.stop()
