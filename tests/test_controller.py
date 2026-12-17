"""状态机与监控线程测试。"""

from __future__ import annotations

import time

import numpy as np
import pytest

from qqsg_qixin.config import AppConfig
from qqsg_qixin.controller import Action, ControlStateMachine, Decision


# ---------------------------------------------------------------------------
# 状态机测试
# ---------------------------------------------------------------------------


def test_action_enum_values():
    assert Action.NONE.value == "none"
    assert Action.ENABLE.value == "enable"
    assert Action.DISABLE.value == "disable"
    assert Action.ENABLE == "enable"


def test_flashing_and_ready_enables():
    sm = ControlStateMachine(stop_grace_ms=2000, click_cooldown_ms=1500)
    decision = sm.step(1000, True, "ready")
    assert isinstance(decision, Decision)
    assert decision.action is Action.ENABLE
    assert decision.flashing is True
    assert decision.qixin_state == "ready"
    assert decision.reason
    assert sm.flashing is True
    assert sm.last_yellow_ms == 1000


def test_flashing_and_cooldown_does_not_click():
    sm = ControlStateMachine()
    decision = sm.step(1000, True, "cooldown")
    assert decision.action is Action.NONE
    assert decision.flashing is True
    assert decision.qixin_state == "cooldown"
    assert "CD" in decision.reason


def test_flashing_and_active_no_action():
    sm = ControlStateMachine()
    decision = sm.step(1000, True, "active")
    assert decision.action is Action.NONE
    assert decision.flashing is True


def test_not_flashing_and_ready_no_action():
    sm = ControlStateMachine()
    decision = sm.step(0, False, "ready")
    assert decision.action is Action.NONE
    assert decision.flashing is False


def test_unknown_state_no_action():
    sm = ControlStateMachine()
    assert sm.step(0, True, "unknown").action is Action.NONE
    assert sm.step(100, False, "unknown").action is Action.NONE
    assert sm.step(3000, False, "unknown").action is Action.NONE


def test_short_normal_gap_does_not_disable():
    """闪烁中 0.5s 正常间隙（远小于 stop_grace=2000）不应触发 DISABLE。"""
    sm = ControlStateMachine(stop_grace_ms=2000, click_cooldown_ms=1500)
    assert sm.step(0, True, "active").action is Action.NONE
    # 500ms 正常间隙：仍处于闪烁中，不关闭齐心
    d = sm.step(500, False, "active")
    assert d.flashing is True
    assert d.action is Action.NONE
    # 再次变黄，继续闪烁
    d = sm.step(1000, True, "active")
    assert d.flashing is True
    assert d.action is Action.NONE
    # 再来一次 500ms 间隙
    d = sm.step(1500, False, "active")
    assert d.flashing is True
    assert d.action is Action.NONE
    # 间隙中若齐心可启用，仍视为闪烁 -> ENABLE
    d = sm.step(1600, False, "ready")
    assert d.flashing is True
    assert d.action is Action.ENABLE


def test_flashing_expires_after_grace_boundary():
    """超过 stop_grace_ms 才判定停止闪烁；恰好等于时仍闪烁。"""
    sm = ControlStateMachine(stop_grace_ms=2000)
    assert sm.step(0, True, "active").flashing is True
    # 差值恰为 2000，不大于 stop_grace_ms -> 仍闪烁
    d = sm.step(2000, False, "active")
    assert d.flashing is True
    assert d.action is Action.NONE
    # 差值 2001 > 2000 -> 停止闪烁，齐心开启中 -> DISABLE
    d = sm.step(2001, False, "active")
    assert d.flashing is False
    assert d.action is Action.DISABLE
    assert sm.flashing is False


def test_stops_flashing_and_active_disables():
    sm = ControlStateMachine(stop_grace_ms=2000, click_cooldown_ms=1500)
    assert sm.step(1000, True, "active").action is Action.NONE
    # 2.5s 未再检测到黄 -> 停止闪烁
    d = sm.step(3500, False, "active")
    assert d.flashing is False
    assert d.action is Action.DISABLE
    assert d.qixin_state == "active"


def test_click_cooldown_prevents_repeat_click():
    sm = ControlStateMachine(stop_grace_ms=2000, click_cooldown_ms=1500)
    d = sm.step(1000, True, "ready")
    assert d.action is Action.ENABLE
    sm.mark_clicked(1000)
    assert sm.last_click_ms == 1000

    # 冷却期内（差值 < 1500）不点击
    d = sm.step(1200, True, "ready")
    assert d.action is Action.NONE
    assert d.reason == "点击冷却中"
    d = sm.step(2499, True, "ready")
    assert d.action is Action.NONE
    assert d.reason == "点击冷却中"

    # 冷却结束（差值 == 1500）可再次点击
    d = sm.step(2500, True, "ready")
    assert d.action is Action.ENABLE


def test_click_cooldown_also_blocks_disable():
    sm = ControlStateMachine(click_cooldown_ms=1500)
    assert sm.step(0, False, "active").action is Action.DISABLE
    sm.mark_clicked(0)
    d = sm.step(500, False, "active")
    assert d.action is Action.NONE
    assert d.reason == "点击冷却中"
    d = sm.step(1500, False, "active")
    assert d.action is Action.DISABLE


def test_flashing_state_still_updates_during_click_cooldown():
    """点击冷却期间仍应正常维护闪烁状态。"""
    sm = ControlStateMachine(stop_grace_ms=2000, click_cooldown_ms=1500)
    assert sm.step(0, True, "ready").action is Action.ENABLE
    sm.mark_clicked(0)
    # 冷却期内检测到黄，应更新 last_yellow_ms / flashing
    d = sm.step(500, True, "ready")
    assert d.action is Action.NONE
    assert sm.flashing is True
    assert sm.last_yellow_ms == 500
    # 冷却已过，且 500 + 2000 < 3000 已超 grace -> 停止闪烁 + active -> DISABLE
    d = sm.step(3000, False, "active")
    assert d.action is Action.DISABLE
    assert d.flashing is False


def test_reset_clears_state():
    sm = ControlStateMachine(stop_grace_ms=2000, click_cooldown_ms=1500)
    assert sm.step(100, True, "ready").action is Action.ENABLE
    sm.mark_clicked(100)
    assert sm.flashing is True
    assert sm.last_yellow_ms == 100
    assert sm.last_click_ms == 100

    sm.reset()
    assert sm.flashing is False
    assert sm.last_yellow_ms is None
    assert sm.last_click_ms is None

    # reset 后冷却清除：立即可以再次 ENABLE
    d = sm.step(200, True, "ready")
    assert d.action is Action.ENABLE
    # reset 后不处于闪烁：active 直接 DISABLE（无残留闪烁状态）
    sm.reset()
    d = sm.step(300, False, "active")
    assert d.flashing is False
    assert d.action is Action.DISABLE


# ---------------------------------------------------------------------------
# MonitorWorker 测试（依赖并行实现的 vision/input_win 模块，延迟导入）
# ---------------------------------------------------------------------------


class _FakeCapture:
    instances: list["_FakeCapture"] = []
    raise_on_grab: Exception | None = None

    def __init__(self):
        self.closed = False
        _FakeCapture.instances.append(self)

    def grab(self):
        if _FakeCapture.raise_on_grab is not None:
            raise _FakeCapture.raise_on_grab
        return np.zeros((8, 8, 3), dtype=np.uint8)

    def close(self):
        self.closed = True


def _patch_worker_deps(monkeypatch, worker_mod, *, hwnd=4242, is_fg=True, bring_ok=True):
    """替换 worker 的截屏/识别/窗口/点击依赖，返回调用记录。"""
    calls = {
        "find_game_window": [],
        "get_window_rect": [],
        "is_foreground": [],
        "bring_to_foreground": [],
        "click_at": [],
        "observe_avatars": [],
        "detect_qixin": [],
        "observe_args": [],
    }
    _FakeCapture.instances = []
    _FakeCapture.raise_on_grab = None
    monkeypatch.setattr(worker_mod, "ScreenCapture", _FakeCapture)

    def fake_find(keyword="QQ三国"):
        calls["find_game_window"].append(keyword)
        return hwnd

    def fake_rect(h):
        calls["get_window_rect"].append(h)
        return (0, 0, 1280, 720)

    def fake_is_fg(h):
        calls["is_foreground"].append(h)
        return is_fg

    def fake_bring(h):
        calls["bring_to_foreground"].append(h)
        return bring_ok

    def fake_click(x, y, restore_cursor=True):
        calls["click_at"].append((x, y, restore_cursor))
        return True

    def fake_observe(mode, frame, selection=None, template_bgr=None,
                     yellow_threshold=0.5, boxed_match_threshold=0.6,
                     search_rect=None):
        calls["observe_avatars"].append(mode)
        calls["observe_args"].append(
            {
                "mode": mode,
                "selection": selection,
                "template_bgr": template_bgr,
                "yellow_threshold": yellow_threshold,
                "boxed_match_threshold": boxed_match_threshold,
                "search_rect": search_rect,
            }
        )
        return worker_mod.AvatarObservation(
            yellow_now=True, located=True, message="队长头像闪烁"
        )

    def fake_detect(frame, threshold=0.8):
        calls["detect_qixin"].append(threshold)
        return worker_mod.QixinObservation("ready", (385, 177), 0.99)

    monkeypatch.setattr(worker_mod.input_win, "find_game_window", fake_find)
    monkeypatch.setattr(worker_mod.input_win, "get_window_rect", fake_rect)
    monkeypatch.setattr(worker_mod.input_win, "is_foreground", fake_is_fg)
    monkeypatch.setattr(worker_mod.input_win, "bring_to_foreground", fake_bring)
    monkeypatch.setattr(worker_mod.input_win, "click_at", fake_click)
    monkeypatch.setattr(worker_mod, "observe_avatars", fake_observe)
    monkeypatch.setattr(worker_mod, "detect_qixin", fake_detect)
    return calls


def _wait_until(predicate, timeout=3.0, interval=0.01):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return predicate()


def test_worker_status_snapshot_and_stop_before_start():
    import qqsg_qixin.worker as worker_mod

    snap = worker_mod.StatusSnapshot(
        running=True,
        mode="leader",
        avatar_text="a",
        qixin_text="b",
        last_action_text="c",
    )
    assert snap.running is True
    assert snap.mode == "leader"
    assert snap.avatar_text == "a"
    assert snap.qixin_text == "b"
    assert snap.last_action_text == "c"

    # 未启动时 stop() 安全幂等，不阻塞
    worker = worker_mod.MonitorWorker(AppConfig(), None)
    worker.stop()
    worker.stop()


def test_worker_clicks_enable_and_emits_status(monkeypatch):
    import qqsg_qixin.worker as worker_mod
    from PySide6.QtCore import Qt

    calls = _patch_worker_deps(monkeypatch, worker_mod)
    cfg = AppConfig(
        mode="leader",
        poll_interval_ms=10,
        stop_grace_ms=2000,
        click_cooldown_ms=60000,
    )
    worker = worker_mod.MonitorWorker(cfg, None)
    statuses = []
    logs = []
    worker.status_changed.connect(
        lambda s: statuses.append(s), Qt.ConnectionType.DirectConnection
    )
    worker.log_message.connect(
        lambda m: logs.append(m), Qt.ConnectionType.DirectConnection
    )

    worker.start()
    try:
        assert _wait_until(lambda: len(calls["click_at"]) >= 1), "未发生点击"
    finally:
        worker.stop()

    assert not worker.isRunning()
    # 冷却期内不重复点击
    assert len(calls["click_at"]) == 1
    assert calls["click_at"][0][:2] == (385, 177)
    # is_foreground 为 True，无需 bring_to_foreground
    assert calls["bring_to_foreground"] == []
    # 传入 observe_avatars 的参数正确
    assert calls["observe_args"][0]["mode"] == "leader"
    assert calls["observe_args"][0]["search_rect"] == (0, 0, 320, 720)
    assert calls["detect_qixin"][0] == cfg.qixin_match_threshold
    # 日志与状态
    assert any("开启齐心" in line for line in logs)
    assert any(s.running and s.qixin_text == "可启用" for s in statuses)
    assert any(s.running and s.avatar_text == "队长头像闪烁" for s in statuses)
    assert statuses[-1].running is False
    assert "开启齐心" in statuses[-1].last_action_text
    # 截屏已关闭
    assert _FakeCapture.instances and _FakeCapture.instances[-1].closed is True


def test_worker_foreground_failure_skips_click_and_marks_clicked(monkeypatch):
    import qqsg_qixin.worker as worker_mod
    from PySide6.QtCore import Qt

    calls = _patch_worker_deps(monkeypatch, worker_mod, is_fg=False, bring_ok=False)
    cfg = AppConfig(
        mode="leader",
        poll_interval_ms=10,
        stop_grace_ms=2000,
        click_cooldown_ms=60000,
    )
    worker = worker_mod.MonitorWorker(cfg, None)
    logs = []
    worker.log_message.connect(
        lambda m: logs.append(m), Qt.ConnectionType.DirectConnection
    )
    worker.start()
    try:
        assert _wait_until(lambda: len(calls["bring_to_foreground"]) >= 1)
        # 失败后 mark_clicked -> 冷却期内不再尝试切前台
        time.sleep(0.1)
    finally:
        worker.stop()

    assert calls["click_at"] == []
    assert len(calls["bring_to_foreground"]) == 1
    assert any("无法切回游戏窗口" in line for line in logs)


def test_worker_no_window_throttles_log(monkeypatch):
    import qqsg_qixin.worker as worker_mod
    from PySide6.QtCore import Qt

    calls = _patch_worker_deps(monkeypatch, worker_mod, hwnd=None)
    cfg = AppConfig(mode="leader", poll_interval_ms=10)
    worker = worker_mod.MonitorWorker(cfg, None)
    statuses = []
    logs = []
    worker.status_changed.connect(
        lambda s: statuses.append(s), Qt.ConnectionType.DirectConnection
    )
    worker.log_message.connect(
        lambda m: logs.append(m), Qt.ConnectionType.DirectConnection
    )
    worker.start()
    try:
        assert _wait_until(lambda: len(statuses) >= 3)
    finally:
        worker.stop()

    assert calls["click_at"] == []
    assert calls["observe_avatars"] == []
    window_logs = [line for line in logs if "未找到游戏窗口" in line]
    assert len(window_logs) == 1  # 5s 限频
    assert any(s.avatar_text == "未找到游戏窗口" for s in statuses)
    assert statuses[-1].running is False


def test_worker_capture_error_throttles_log(monkeypatch):
    import qqsg_qixin.worker as worker_mod
    from PySide6.QtCore import Qt

    calls = _patch_worker_deps(monkeypatch, worker_mod)
    _FakeCapture.raise_on_grab = RuntimeError("lock screen")
    cfg = AppConfig(mode="leader", poll_interval_ms=10)
    worker = worker_mod.MonitorWorker(cfg, None)
    statuses = []
    logs = []
    worker.status_changed.connect(
        lambda s: statuses.append(s), Qt.ConnectionType.DirectConnection
    )
    worker.log_message.connect(
        lambda m: logs.append(m), Qt.ConnectionType.DirectConnection
    )
    worker.start()
    try:
        assert _wait_until(lambda: len(statuses) >= 3)
    finally:
        worker.stop()

    assert calls["find_game_window"] == []
    capture_logs = [line for line in logs if "截屏失败" in line]
    assert len(capture_logs) == 1  # 5s 限频
    assert any(s.avatar_text == "截屏失败" for s in statuses)
    assert statuses[-1].running is False
    assert _FakeCapture.instances[-1].closed is True
