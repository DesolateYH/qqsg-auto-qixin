from pathlib import Path

import cv2
import numpy as np
import pytest

from qqsg_qixin.vision.qixin_panel import (
    QIXIN_STATE_LABELS,
    QixinObservation,
    detect_qixin,
)
from qqsg_qixin.vision.templates import load_template

IMAGES = Path(__file__).resolve().parents[1] / "docs" / "images"


def _load(name: str) -> np.ndarray:
    img = cv2.imread(str(IMAGES / name))
    assert img is not None, f"Failed to load {name}"
    return img


def _assert_center(
    obs: QixinObservation, expected: tuple[int, int], tolerance: int = 2
) -> None:
    assert obs.button_center is not None
    cx, cy = obs.button_center
    assert abs(cx - expected[0]) <= tolerance
    assert abs(cy - expected[1]) <= tolerance


def test_state_labels():
    assert QIXIN_STATE_LABELS == {
        "active": "开启中",
        "ready": "可启用",
        "cooldown": "CD 中",
        "unknown": "未找到面板",
    }


def test_detect_active():
    obs = detect_qixin(_load("exp-bonus-qixin-active.png"))
    assert isinstance(obs, QixinObservation)
    assert obs.state == "active"
    assert obs.score >= 0.8
    _assert_center(obs, (385, 177))


def test_detect_ready():
    obs = detect_qixin(_load("exp-bonus-qixin-ready.png"))
    assert obs.state == "ready"
    assert obs.score >= 0.8
    _assert_center(obs, (373, 181))


@pytest.mark.parametrize(
    ("filename", "expected_center"),
    [
        ("exp-bonus-qixin-cooldown-1.png", (372, 184)),
        ("exp-bonus-qixin-cooldown-2.png", (384, 186)),
        ("exp-bonus-qixin-cooldown-3.png", (383, 174)),
    ],
)
def test_detect_cooldown(filename, expected_center):
    obs = detect_qixin(_load(filename))
    assert obs.state == "cooldown"
    assert obs.score >= 0.8
    _assert_center(obs, expected_center)


def test_game_window_full_unknown():
    obs = detect_qixin(_load("game-window-full.png"))
    assert obs.state == "unknown"
    assert obs.button_center is None
    assert obs.score < 0.8


def test_blank_image_unknown():
    blank = np.zeros((300, 300, 3), dtype=np.uint8)
    obs = detect_qixin(blank)
    assert obs.state == "unknown"
    assert obs.button_center is None
    assert obs.score == 0.0


def test_empty_and_invalid_frames_do_not_raise():
    for frame in (
        None,
        np.zeros((0, 0, 3), dtype=np.uint8),
        np.zeros((20, 20, 3), dtype=np.uint8),
        np.zeros((100, 100), dtype=np.uint8),
    ):
        obs = detect_qixin(frame)
        assert obs.state == "unknown"
        assert obs.button_center is None


def test_threshold_forwarded_to_label_match():
    obs = detect_qixin(_load("exp-bonus-qixin-active.png"), threshold=1.01)
    assert obs.state == "unknown"
    assert obs.button_center is None


def test_button_region_out_of_bounds_returns_unknown():
    label = load_template("qixin_label.png")
    lh, lw = label.shape[:2]

    # 标签在右侧，按钮区域超出右边界
    right_edge = np.zeros((120, lw + 200, 3), dtype=np.uint8)
    right_edge[10 : 10 + lh, 10 : 10 + lw] = label
    obs = detect_qixin(right_edge)
    assert obs.state == "unknown"
    assert obs.button_center is None
    assert obs.score >= 0.8

    # 标签在顶部，按钮区域 y 坐标为 -1，超出上边界
    top_edge = np.zeros((120, 500, 3), dtype=np.uint8)
    top_edge[0:lh, 10 : 10 + lw] = label
    obs = detect_qixin(top_edge)
    assert obs.state == "unknown"
    assert obs.button_center is None
