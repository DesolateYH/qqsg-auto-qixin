"""齐心面板定位与三态识别。"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from qqsg_qixin.vision.templates import load_template, match_template

QIXIN_STATE_LABELS = {
    "active": "开启中",
    "ready": "可启用",
    "cooldown": "CD 中",
    "unknown": "未找到面板",
}

LABEL_TEMPLATE = "qixin_label.png"
PAUSE_TEMPLATE = "qixin_pause.png"
PLAY_TEMPLATE = "qixin_play.png"

BUTTON_OFFSET_X = 319
BUTTON_OFFSET_Y = -1
BUTTON_WIDTH = 23
BUTTON_HEIGHT = 37
CENTER_OFFSET_X = 330
CENTER_OFFSET_Y = 17

# 按钮内部区域（相对按钮左上角）
INNER_Y = slice(5, 32)
INNER_X = slice(3, 20)
BLUE_MEAN_SATURATION_THRESHOLD = 150.0


@dataclass
class QixinObservation:
    state: str  # "active" | "ready" | "cooldown" | "unknown"
    button_center: tuple[int, int] | None
    score: float


def detect_qixin(frame_bgr: np.ndarray, threshold: float = 0.8) -> QixinObservation:
    """在整屏 BGR 帧中定位齐心按钮并识别三态。

    返回的 ``score`` 为决定性匹配的得分：未命中/越界为标签匹配得分，
    ``cooldown`` 为标签匹配得分，``active``/``ready`` 为对应图标匹配得分。
    """
    if (
        frame_bgr is None
        or not isinstance(frame_bgr, np.ndarray)
        or frame_bgr.size == 0
        or frame_bgr.ndim != 3
        or frame_bgr.shape[2] != 3
    ):
        return QixinObservation("unknown", None, 0.0)

    label_score, label_rect = match_template(
        frame_bgr, load_template(LABEL_TEMPLATE), threshold=threshold
    )
    if label_rect is None:
        return QixinObservation("unknown", None, float(label_score))

    lx, ly = label_rect[0], label_rect[1]
    bx = lx + BUTTON_OFFSET_X
    by = ly + BUTTON_OFFSET_Y
    frame_h, frame_w = frame_bgr.shape[:2]
    if (
        bx < 0
        or by < 0
        or bx + BUTTON_WIDTH > frame_w
        or by + BUTTON_HEIGHT > frame_h
    ):
        return QixinObservation("unknown", None, float(label_score))

    button = frame_bgr[by : by + BUTTON_HEIGHT, bx : bx + BUTTON_WIDTH]
    if button.shape[0] != BUTTON_HEIGHT or button.shape[1] != BUTTON_WIDTH:
        return QixinObservation("unknown", None, float(label_score))

    button_hsv = cv2.cvtColor(button, cv2.COLOR_BGR2HSV)
    mean_saturation = float(button_hsv[INNER_Y, INNER_X, 1].mean())
    center = (lx + CENTER_OFFSET_X, ly + CENTER_OFFSET_Y)

    if mean_saturation <= BLUE_MEAN_SATURATION_THRESHOLD:
        return QixinObservation("cooldown", center, float(label_score))

    pause_score, _ = match_template(
        button, load_template(PAUSE_TEMPLATE), threshold=0.0
    )
    play_score, _ = match_template(
        button, load_template(PLAY_TEMPLATE), threshold=0.0
    )
    if pause_score >= play_score:
        return QixinObservation("active", center, float(pause_score))
    return QixinObservation("ready", center, float(play_score))
