from pathlib import Path

import cv2
import numpy as np
import pytest

from qqsg_qixin.vision.avatars import (
    AvatarBox,
    AvatarObservation,
    detect_avatars,
    find_leader,
    is_avatar_yellow_at,
    is_yellow,
    locate_by_template,
    observe_avatars,
    yellow_ratio,
)

IMAGES = Path(__file__).resolve().parents[1] / "docs" / "images"


def load_image(name: str) -> np.ndarray:
    img = cv2.imread(str(IMAGES / name))
    assert img is not None, f"failed to load {name}"
    return img


def _gold_mask(region: np.ndarray) -> np.ndarray:
    b = region[:, :, 0].astype(np.int16)
    g = region[:, :, 1].astype(np.int16)
    r = region[:, :, 2].astype(np.int16)
    return (r > 170) & (g > 120) & (b < 90) & ((r - b) > 90)


# ---------------------------------------------------------------------------
# yellow_ratio / is_yellow
# ---------------------------------------------------------------------------


def test_yellow_ratio_and_is_yellow_on_avatar_crops():
    a1 = load_image("avatar-1.png")
    a2 = load_image("avatar-2.png")

    roi1 = a1[20:49, 14:45]
    roi2 = a2[12:44, 14:42]

    ratio1 = yellow_ratio(roi1)
    ratio2 = yellow_ratio(roi2)
    assert ratio1 == pytest.approx(0.86, abs=0.02)
    assert ratio2 == pytest.approx(0.26, abs=0.02)

    assert is_yellow(roi1) is True
    assert is_yellow(roi2) is False
    # 阈值参数生效
    assert is_yellow(roi1, threshold=0.95) is False
    assert is_yellow(roi2, threshold=0.2) is True


def test_yellow_ratio_on_synthetic_and_empty_rois():
    assert yellow_ratio(np.zeros((0, 0, 3), dtype=np.uint8)) == 0.0

    yellow = np.full((10, 10, 3), (0, 255, 255), dtype=np.uint8)  # BGR 纯黄
    assert yellow_ratio(yellow) == pytest.approx(1.0)
    assert is_yellow(yellow) is True

    white = np.full((10, 10, 3), (255, 255, 255), dtype=np.uint8)
    assert yellow_ratio(white) == 0.0
    assert is_yellow(white) is False

    black = np.zeros((10, 10, 3), dtype=np.uint8)
    assert yellow_ratio(black) == 0.0

    green = np.full((10, 10, 3), (0, 255, 0), dtype=np.uint8)
    assert yellow_ratio(green) == 0.0


# ---------------------------------------------------------------------------
# detect_avatars / find_leader
# ---------------------------------------------------------------------------


def test_detect_avatars_party_bar_normal():
    party = load_image("party-bar-normal.png")
    boxes = detect_avatars(party)

    assert len(boxes) == 2
    assert [b.rect for b in boxes] == [(22, 25, 37, 40), (22, 67, 37, 40)]
    assert [b.is_leader for b in boxes] == [True, False]
    assert [b.is_yellow for b in boxes] == [False, False]
    assert boxes[0].yellow_ratio == pytest.approx(0.159, abs=0.01)
    assert boxes[1].yellow_ratio == pytest.approx(0.055, abs=0.01)


def test_detect_avatars_party_bar_normal_with_explicit_search_rect():
    party = load_image("party-bar-normal.png")
    boxes = detect_avatars(party, search_rect=(0, 0, party.shape[1], party.shape[0]))
    assert [b.rect for b in boxes] == [(22, 25, 37, 40), (22, 67, 37, 40)]
    assert [b.is_leader for b in boxes] == [True, False]


def test_detect_avatars_game_window_full():
    full = load_image("game-window-full.png")
    boxes = detect_avatars(full)

    assert len(boxes) == 2
    assert [b.rect for b in boxes] == [(0, 368, 37, 40), (0, 410, 37, 40)]
    assert [b.is_leader for b in boxes] == [True, False]
    assert [b.is_yellow for b in boxes] == [False, False]
    assert boxes[0].yellow_ratio == pytest.approx(0.159, abs=0.01)
    assert boxes[1].yellow_ratio == pytest.approx(0.055, abs=0.01)


def test_game_window_yellow_annotation_does_not_interfere():
    """完整截图上屏幕最左侧 2px 有黄色标注线，不能干扰队长/黄色判断。"""
    full = load_image("game-window-full.png")

    # 确认标注线确实存在：若队长区域包含最左侧 2px，金色像素数会超过阈值。
    annotation = full[363:377, 0:2]
    assert int(_gold_mask(annotation).sum()) >= 15

    boxes = detect_avatars(full)
    assert [b.is_leader for b in boxes] == [True, False]
    assert [b.is_yellow for b in boxes] == [False, False]


def test_detect_avatars_yellow_threshold_parameter():
    full = load_image("game-window-full.png")
    boxes = detect_avatars(full, yellow_threshold=0.1)
    assert boxes[0].is_yellow is True
    assert boxes[1].is_yellow is False


def test_detect_avatars_search_rect_restricts_and_converts_coordinates():
    party = load_image("party-bar-normal.png")

    # 仅覆盖第一条血条（bar y=49..51）
    boxes = detect_avatars(party, search_rect=(0, 0, 200, 60))
    assert [b.rect for b in boxes] == [(22, 25, 37, 40)]

    # 偏移搜索区域，血条坐标需换算回整帧坐标
    boxes = detect_avatars(party, search_rect=(50, 40, 100, 30))
    assert [b.rect for b in boxes] == [(22, 25, 37, 40)]

    assert detect_avatars(party, search_rect=(0, 0, 10, 10)) == []
    assert detect_avatars(party, search_rect=(500, 500, 10, 10)) == []
    assert detect_avatars(party, search_rect=(-100, -100, 50, 50)) == []


def test_detect_avatars_default_left_25_percent_region():
    frame = np.zeros((200, 400, 3), dtype=np.uint8)
    # 左 25% 宽 = 100px，只检测该区域内的血条
    frame[50:54, 50:100] = (0, 255, 0)
    frame[50:54, 250:330] = (0, 255, 0)

    boxes = detect_avatars(frame)
    assert [b.rect for b in boxes] == [(9, 26, 37, 40)]


def test_detect_avatars_empty_or_blank_frames():
    assert detect_avatars(np.zeros((100, 100, 3), dtype=np.uint8)) == []
    assert detect_avatars(np.zeros((0, 0, 3), dtype=np.uint8)) == []
    assert detect_avatars(None) == []  # type: ignore[arg-type]


def test_find_leader():
    non_leader = AvatarBox(rect=(0, 0, 37, 40), is_leader=False, yellow_ratio=0.1, is_yellow=False)
    leader = AvatarBox(rect=(0, 50, 37, 40), is_leader=True, yellow_ratio=0.1, is_yellow=False)

    assert find_leader([]) is None
    assert find_leader([non_leader]) is None
    assert find_leader([non_leader, leader]) is leader


# ---------------------------------------------------------------------------
# locate_by_template / is_avatar_yellow_at
# ---------------------------------------------------------------------------


def test_locate_by_template_on_game_window_full():
    full = load_image("game-window-full.png")
    party = load_image("party-bar-normal.png")
    template = party[67:107, 22:59]

    rect = locate_by_template(full, template)
    assert rect == (0, 410, 37, 40)


def test_locate_by_template_threshold_and_small_frame():
    full = load_image("game-window-full.png")
    party = load_image("party-bar-normal.png")
    template = party[67:107, 22:59]

    assert locate_by_template(full, template, threshold=0.99) is None
    assert locate_by_template(full[:10, :10], template) is None
    assert locate_by_template(full, None) is None  # type: ignore[arg-type]


def test_is_avatar_yellow_at():
    a1 = load_image("avatar-1.png")
    a2 = load_image("avatar-2.png")
    full = load_image("game-window-full.png")

    assert is_avatar_yellow_at(a1, (10, 16, 40, 37)) is True
    assert is_avatar_yellow_at(a2, (10, 8, 36, 40)) is False
    assert is_avatar_yellow_at(full, (0, 368, 37, 40)) is False
    assert is_avatar_yellow_at(full, (0, 410, 37, 40)) is False

    # 越界 / 空 ROI
    assert is_avatar_yellow_at(a1, (500, 500, 40, 40)) is False
    assert is_avatar_yellow_at(a1, (10, 10, 4, 4)) is False
    assert is_avatar_yellow_at(np.zeros((0, 0, 3), dtype=np.uint8), (0, 0, 37, 40)) is False


# ---------------------------------------------------------------------------
# observe_avatars
# ---------------------------------------------------------------------------


def test_observe_avatars_leader_on_full():
    full = load_image("game-window-full.png")
    obs = observe_avatars("leader", full)
    assert isinstance(obs, AvatarObservation)
    assert obs.located is True
    assert obs.yellow_now is False
    assert "队长头像" in obs.message
    assert "0.16" in obs.message
    assert "未闪烁" in obs.message


def test_observe_avatars_any_on_full():
    full = load_image("game-window-full.png")
    obs = observe_avatars("any", full)
    assert obs.located is True
    assert obs.yellow_now is False
    assert "2" in obs.message
    assert "0" in obs.message
    assert "头像" in obs.message
    assert "闪烁" in obs.message


def test_observe_avatars_not_found():
    blank = np.zeros((200, 300, 3), dtype=np.uint8)

    leader_obs = observe_avatars("leader", blank)
    assert leader_obs.located is False
    assert leader_obs.yellow_now is False
    assert leader_obs.message == "未找到队长头像"

    any_obs = observe_avatars("any", blank)
    assert any_obs.located is False
    assert any_obs.yellow_now is False
    assert any_obs.message == "未找到队伍头像"


def test_observe_avatars_boxed_template():
    full = load_image("game-window-full.png")
    party = load_image("party-bar-normal.png")
    template = party[67:107, 22:59]

    obs = observe_avatars(
        "boxed_template",
        full,
        selection=(22, 67, 37, 40),
        template_bgr=template,
    )
    assert obs.located is True
    assert obs.yellow_now is False

    assert observe_avatars("boxed_template", full, selection=None, template_bgr=template).message == "未框选头像"
    assert observe_avatars("boxed_template", full, selection=(0, 0, 37, 40), template_bgr=None).message == "未框选头像"

    missing = observe_avatars(
        "boxed_template",
        full[:10, :10],
        selection=(22, 67, 37, 40),
        template_bgr=template,
    )
    assert missing.located is False
    assert missing.yellow_now is False
    assert missing.message == "未定位到框选头像"


def test_observe_avatars_boxed_fixed():
    a1 = load_image("avatar-1.png")
    a2 = load_image("avatar-2.png")

    obs1 = observe_avatars("boxed_fixed", a1, selection=(10, 16, 40, 37))
    assert obs1.located is True
    assert obs1.yellow_now is True

    obs2 = observe_avatars("boxed_fixed", a2, selection=(10, 8, 36, 40))
    assert obs2.located is True
    assert obs2.yellow_now is False

    no_selection = observe_avatars("boxed_fixed", a1, selection=None)
    assert no_selection.located is False
    assert no_selection.yellow_now is False
    assert no_selection.message == "未框选头像"

    outside = observe_avatars("boxed_fixed", a1, selection=(500, 500, 40, 40))
    assert outside.located is False
    assert outside.yellow_now is False
    assert outside.message == "框选区域超出画面"


def test_observe_avatars_unknown_mode():
    full = load_image("game-window-full.png")
    obs = observe_avatars("unknown-mode", full)
    assert obs.located is False
    assert obs.yellow_now is False
