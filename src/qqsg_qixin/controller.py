"""齐心开关控制状态机（纯逻辑，无 UI 依赖，可注入时间便于测试）。"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Action(str, Enum):
    """状态机每轮输出的动作。"""

    NONE = "none"
    ENABLE = "enable"
    DISABLE = "disable"


@dataclass
class Decision:
    """一次 step 的决策结果。"""

    action: Action
    flashing: bool
    qixin_state: str
    reason: str


class ControlStateMachine:
    """根据头像闪烁状态与齐心按钮三态决定是否点击。

    逻辑见设计文档第 5 节：
    1. 任意一帧黄 -> 记录 last_yellow_ms，进入闪烁中；
    2. 非黄且超过 stop_grace_ms 未再黄 -> 退出闪烁中；
    3. 点击冷却期内不点击；
    4. 闪烁中 + ready -> ENABLE；
    5. 未闪烁 + active -> DISABLE；
    6. 其他 -> NONE。
    """

    def __init__(self, stop_grace_ms: int = 2000, click_cooldown_ms: int = 1500) -> None:
        self.stop_grace_ms = int(stop_grace_ms)
        self.click_cooldown_ms = int(click_cooldown_ms)
        self.flashing: bool = False
        self.last_yellow_ms: int | None = None
        self.last_click_ms: int | None = None

    def reset(self) -> None:
        """清空全部内部状态。"""
        self.flashing = False
        self.last_yellow_ms = None
        self.last_click_ms = None

    def mark_clicked(self, now_ms: int) -> None:
        """记录一次点击发生的时间，用于点击冷却。"""
        self.last_click_ms = int(now_ms)

    def step(self, now_ms: int, avatar_yellow: bool, qixin_state: str) -> Decision:
        """推进一帧并返回决策。"""
        now_ms = int(now_ms)

        # 1/2. 闪烁去抖
        if avatar_yellow:
            self.last_yellow_ms = now_ms
            self.flashing = True
        elif (
            self.last_yellow_ms is not None
            and now_ms - self.last_yellow_ms > self.stop_grace_ms
        ):
            self.flashing = False

        # 3. 点击冷却
        if (
            self.last_click_ms is not None
            and now_ms - self.last_click_ms < self.click_cooldown_ms
        ):
            return Decision(Action.NONE, self.flashing, qixin_state, "点击冷却中")

        # 4/5/6. 根据闪烁与齐心状态决策
        if self.flashing and qixin_state == "ready":
            return Decision(
                Action.ENABLE,
                self.flashing,
                qixin_state,
                "头像闪烁且齐心可启用，开启齐心",
            )
        if not self.flashing and qixin_state == "active":
            return Decision(
                Action.DISABLE,
                self.flashing,
                qixin_state,
                "头像停止闪烁且齐心开启中，关闭齐心",
            )

        if qixin_state == "cooldown":
            reason = "齐心 CD 中，等待"
        elif qixin_state == "unknown":
            reason = "未找到齐心面板"
        elif self.flashing and qixin_state == "active":
            reason = "头像闪烁中，齐心已开启，无需操作"
        elif not self.flashing and qixin_state == "ready":
            reason = "头像未闪烁，齐心可启用，无需操作"
        else:
            reason = "无需操作"
        return Decision(Action.NONE, self.flashing, qixin_state, reason)
