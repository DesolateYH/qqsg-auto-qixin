"""后台监控线程：截屏 -> 识别 -> 状态机决策 -> 必要时点击。"""

from __future__ import annotations

from dataclasses import dataclass
import threading
import time

import numpy as np
from PySide6.QtCore import QThread, Signal

from qqsg_qixin import input_win
from qqsg_qixin.capture import ScreenCapture
from qqsg_qixin.config import AppConfig
from qqsg_qixin.controller import Action, ControlStateMachine
from qqsg_qixin.vision.avatars import AvatarObservation, observe_avatars
from qqsg_qixin.vision.qixin_panel import (
    QIXIN_STATE_LABELS,
    QixinObservation,
    detect_qixin,
)

THROTTLE_LOG_MS = 5000
INITIAL_ACTION_TEXT = "暂无"


@dataclass
class StatusSnapshot:
    """发送给主窗口的状态快照。"""

    running: bool
    mode: str
    avatar_text: str
    qixin_text: str
    last_action_text: str


class MonitorWorker(QThread):
    """轮询监控线程。"""

    status_changed = Signal(object)  # StatusSnapshot
    log_message = Signal(str)

    def __init__(
        self,
        config: AppConfig,
        selection_template: np.ndarray | None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.config = config
        self.selection_template = selection_template
        self._stop_event = threading.Event()
        self._state_machine = ControlStateMachine(
            stop_grace_ms=config.stop_grace_ms,
            click_cooldown_ms=config.click_cooldown_ms,
        )
        self._last_log_ms: dict[str, int] = {}

    # ------------------------------------------------------------------ 控制
    def stop(self) -> None:
        """请求停止并尽量等待线程退出。安全幂等，未启动时立即返回。"""
        self._stop_event.set()
        if self.isRunning():
            self.wait(5000)

    # ------------------------------------------------------------------ 内部工具
    def _log_throttled(self, key: str, message: str, now_ms: int) -> None:
        last = self._last_log_ms.get(key)
        if last is None or now_ms - last >= THROTTLE_LOG_MS:
            self._last_log_ms[key] = now_ms
            self.log_message.emit(message)

    def _emit_status(
        self,
        running: bool,
        avatar_text: str,
        qixin_text: str,
        last_action_text: str,
    ) -> None:
        self.status_changed.emit(
            StatusSnapshot(
                running=running,
                mode=self.config.mode,
                avatar_text=avatar_text,
                qixin_text=qixin_text,
                last_action_text=last_action_text,
            )
        )

    # ------------------------------------------------------------------ 主循环
    def run(self) -> None:
        capture = ScreenCapture()
        interval_s = max(int(self.config.poll_interval_ms), 1) / 1000.0
        state_machine = self._state_machine
        state_machine.reset()
        self._last_log_ms.clear()
        last_action_text = INITIAL_ACTION_TEXT

        try:
            while not self._stop_event.is_set():
                started = time.monotonic()
                now_ms = int(started * 1000)

                # 1. 截屏
                try:
                    frame = capture.grab()
                except Exception as exc:  # 锁屏等场景
                    self._log_throttled("capture", f"截屏失败：{exc}", now_ms)
                    self._emit_status(True, "截屏失败", "—", last_action_text)
                    self._stop_event.wait(interval_s)
                    continue

                # 2. 查找游戏窗口
                hwnd = input_win.find_game_window()
                if not hwnd:
                    self._log_throttled("window", "未找到游戏窗口（QQ三国）", now_ms)
                    self._emit_status(True, "未找到游戏窗口", "—", last_action_text)
                    self._stop_event.wait(interval_s)
                    continue

                # 3. 识别头像与齐心面板
                try:
                    window_rect = input_win.get_window_rect(hwnd)
                    search_rect = None
                    if window_rect is not None:
                        wx, wy, ww, wh = window_rect
                        # 队伍头像栏位于游戏窗口左侧一列，只搜索窗口左侧 25% 宽
                        search_rect = (wx, wy, max(1, int(ww * 0.25)), wh)
                    obs: AvatarObservation = observe_avatars(
                        self.config.mode,
                        frame,
                        selection=self.config.selection,
                        template_bgr=self.selection_template,
                        yellow_threshold=self.config.yellow_threshold,
                        boxed_match_threshold=self.config.boxed_match_threshold,
                        search_rect=search_rect,
                    )
                    qobs: QixinObservation = detect_qixin(
                        frame, self.config.qixin_match_threshold
                    )
                except Exception as exc:
                    self._log_throttled("vision", f"图像识别异常：{exc}", now_ms)
                    self._emit_status(True, "识别异常", "—", last_action_text)
                    self._stop_event.wait(interval_s)
                    continue

                if qobs.state == "unknown":
                    self._log_throttled(
                        "qixin_unknown",
                        "未识别到齐心按钮（请确认经验加成面板已打开）",
                        now_ms,
                    )

                # 4. 状态机决策
                avatar_yellow = bool(obs.yellow_now) if obs.located else False
                decision = state_machine.step(now_ms, avatar_yellow, qobs.state)

                # 5. 需要时切前台并点击
                if (
                    decision.action in (Action.ENABLE, Action.DISABLE)
                    and qobs.button_center is not None
                ):
                    verb = "开启" if decision.action is Action.ENABLE else "关闭"
                    center = tuple(qobs.button_center)
                    clicked = False
                    if input_win.is_foreground(hwnd) or input_win.bring_to_foreground(hwnd):
                        clicked = bool(input_win.click_at(*center))
                        if clicked:
                            ts = time.strftime("%H:%M:%S")
                            last_action_text = f"{ts} {verb}齐心 @ {center}"
                            self.log_message.emit(
                                f"{ts} 已点击：{verb}齐心 @ {center}"
                            )
                        else:
                            self._log_throttled(
                                "click_failed", "点击齐心按钮失败", now_ms
                            )
                    else:
                        self._log_throttled(
                            "foreground",
                            "无法切回游戏窗口，跳过点击",
                            now_ms,
                        )
                    # 无论成功失败都进入冷却，避免连点/高频重试
                    state_machine.mark_clicked(now_ms)

                # 6. 发送状态
                self._emit_status(
                    True,
                    obs.message,
                    QIXIN_STATE_LABELS.get(qobs.state, qobs.state),
                    last_action_text,
                )

                # 7. 控制轮询间隔
                elapsed = time.monotonic() - started
                remaining = interval_s - elapsed
                if remaining > 0:
                    self._stop_event.wait(remaining)
        finally:
            try:
                capture.close()
            except Exception:
                pass
            self._emit_status(False, "已停止", "—", last_action_text)
