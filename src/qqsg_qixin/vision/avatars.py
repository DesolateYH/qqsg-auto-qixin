"""头像定位、队长识别与黄色闪烁检测。"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from qqsg_qixin.vision import templates

# 绿色血条颜色阈值（BGR）
GREEN_G_MIN = 170
GREEN_R_MAX = 90
GREEN_B_MAX = 90

# 血条连通域过滤条件
BAR_MIN_W = 40
BAR_MAX_W = 150
BAR_MIN_H = 2
BAR_MAX_H = 10
BAR_MIN_AREA = 100

# 血条到头像框的偏移与头像框尺寸（已标定）
AVATAR_OFFSET_X = 41
AVATAR_OFFSET_Y = 24
AVATAR_W = 37
AVATAR_H = 40

# 队长金色小旗检测：头像框左上角区域与金色像素阈值
LEADER_DX0 = 2
LEADER_DX1 = 24
LEADER_DY0 = -5
LEADER_DY1 = 9
LEADER_MIN_GOLD = 15

# 头像内部 ROI 内缩像素
INNER_MARGIN = 4

# 黄色 HSV 掩码阈值（OpenCV HSV）
YELLOW_H_MIN = 15
YELLOW_H_MAX = 40
YELLOW_S_MIN = 80
YELLOW_V_MIN = 120

DEFAULT_YELLOW_THRESHOLD = 0.5
DEFAULT_BOXED_MATCH_THRESHOLD = 0.6
DEFAULT_SEARCH_WIDTH_RATIO = 0.25


@dataclass
class AvatarBox:
    rect: tuple[int, int, int, int]
    is_leader: bool
    yellow_ratio: float
    is_yellow: bool


@dataclass
class AvatarObservation:
    yellow_now: bool
    located: bool
    message: str


def yellow_ratio(roi_bgr: np.ndarray) -> float:
    """计算 ROI 内黄色像素占比（OpenCV HSV 掩码）。"""
    if roi_bgr is None or getattr(roi_bgr, "size", 0) == 0:
        return 0.0
    hsv = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2HSV)
    h = hsv[:, :, 0]
    s = hsv[:, :, 1]
    v = hsv[:, :, 2]
    mask = (
        (h >= YELLOW_H_MIN)
        & (h <= YELLOW_H_MAX)
        & (s >= YELLOW_S_MIN)
        & (v >= YELLOW_V_MIN)
    )
    return float(mask.mean())


def is_yellow(roi_bgr: np.ndarray, threshold: float = DEFAULT_YELLOW_THRESHOLD) -> bool:
    """判断头像内部 ROI 是否为黄色（闪烁）。"""
    return yellow_ratio(roi_bgr) >= threshold


def _clip_inner_roi(
    frame_bgr: np.ndarray, rect: tuple[int, int, int, int]
) -> np.ndarray | None:
    """取 rect 内缩 INNER_MARGIN 后的 ROI，并裁剪到帧边界内；空则返回 None。"""
    if frame_bgr is None or getattr(frame_bgr, "size", 0) == 0:
        return None
    height, width = frame_bgr.shape[:2]
    x, y, w, h = (int(v) for v in rect)
    x0 = min(max(0, x + INNER_MARGIN), width)
    y0 = min(max(0, y + INNER_MARGIN), height)
    x1 = min(max(0, x + w - INNER_MARGIN), width)
    y1 = min(max(0, y + h - INNER_MARGIN), height)
    if x1 <= x0 or y1 <= y0:
        return None
    return frame_bgr[y0:y1, x0:x1]


def _has_leader_flag(frame_bgr: np.ndarray, avatar_x: int, avatar_y: int) -> bool:
    """统计头像框左上角区域的金色像素数量判断是否队长。"""
    height, width = frame_bgr.shape[:2]
    x0 = min(max(0, avatar_x + LEADER_DX0), width)
    x1 = min(max(0, avatar_x + LEADER_DX1), width)
    y0 = min(max(0, avatar_y + LEADER_DY0), height)
    y1 = min(max(0, avatar_y + LEADER_DY1), height)
    if x1 <= x0 or y1 <= y0:
        return False
    region = frame_bgr[y0:y1, x0:x1]
    b = region[:, :, 0].astype(np.int16)
    g = region[:, :, 1].astype(np.int16)
    r = region[:, :, 2].astype(np.int16)
    gold = (r > 170) & (g > 120) & (b < 90) & ((r - b) > 90)
    return int(gold.sum()) >= LEADER_MIN_GOLD


def _find_green_bars(
    frame_bgr: np.ndarray, x0: int, y0: int, x1: int, y1: int
) -> list[tuple[int, int]]:
    """在帧内区域 [x0, x1) x [y0, y1) 搜索绿色血条，返回整帧坐标下的血条左上角列表。"""
    region = frame_bgr[y0:y1, x0:x1]
    if region.size == 0:
        return []
    b = region[:, :, 0]
    g = region[:, :, 1]
    r = region[:, :, 2]
    mask = ((g > GREEN_G_MIN) & (r < GREEN_R_MAX) & (b < GREEN_B_MAX)).astype(
        np.uint8
    ) * 255
    num, _labels, stats, _centroids = cv2.connectedComponentsWithStats(
        mask, connectivity=8
    )
    bars: list[tuple[int, int]] = []
    for i in range(1, num):
        bx, by, bw, bh, area = (int(v) for v in stats[i])
        if (
            BAR_MIN_W <= bw <= BAR_MAX_W
            and BAR_MIN_H <= bh <= BAR_MAX_H
            and area >= BAR_MIN_AREA
        ):
            bars.append((x0 + bx, y0 + by))
    return bars


def detect_avatars(
    frame_bgr: np.ndarray,
    yellow_threshold: float = DEFAULT_YELLOW_THRESHOLD,
    search_rect: tuple[int, int, int, int] | None = None,
) -> list[AvatarBox]:
    """检测队伍头像框，识别队长与当前是否变黄，按 y 排序返回。"""
    if frame_bgr is None or getattr(frame_bgr, "size", 0) == 0:
        return []
    if getattr(frame_bgr, "ndim", 0) < 2:
        return []
    height, width = frame_bgr.shape[:2]
    if height == 0 or width == 0:
        return []

    if search_rect is not None:
        rx, ry, rw, rh = (int(v) for v in search_rect)
        x0 = max(0, rx)
        y0 = max(0, ry)
        x1 = min(width, rx + rw)
        y1 = min(height, ry + rh)
        if x1 <= x0 or y1 <= y0:
            return []
        bars = _find_green_bars(frame_bgr, x0, y0, x1, y1)
    else:
        default_x1 = max(1, int(width * DEFAULT_SEARCH_WIDTH_RATIO))
        bars = _find_green_bars(frame_bgr, 0, 0, default_x1, height)
        if not bars and default_x1 < width:
            # 裁剪素材（如 party-bar-normal.png）宽度较小时，左侧 25% 区域可能
            # 不含血条，此时回退到整帧搜索。
            bars = _find_green_bars(frame_bgr, 0, 0, width, height)

    avatars: list[AvatarBox] = []
    for bar_x, bar_y in bars:
        ax = bar_x - AVATAR_OFFSET_X
        ay = bar_y - AVATAR_OFFSET_Y
        rect = (ax, ay, AVATAR_W, AVATAR_H)
        roi = _clip_inner_roi(frame_bgr, rect)
        ratio = yellow_ratio(roi) if roi is not None else 0.0
        avatars.append(
            AvatarBox(
                rect=rect,
                is_leader=_has_leader_flag(frame_bgr, ax, ay),
                yellow_ratio=ratio,
                is_yellow=ratio >= yellow_threshold,
            )
        )
    avatars.sort(key=lambda box: (box.rect[1], box.rect[0]))
    return avatars


def find_leader(avatars: list[AvatarBox]) -> AvatarBox | None:
    """返回列表中第一个队长头像；没有则返回 None。"""
    for avatar in avatars:
        if avatar.is_leader:
            return avatar
    return None


def locate_by_template(
    frame_bgr: np.ndarray,
    template_bgr: np.ndarray,
    threshold: float = DEFAULT_BOXED_MATCH_THRESHOLD,
) -> tuple[int, int, int, int] | None:
    """用灰度模板匹配在整帧中定位框选头像，返回 (x, y, w, h) 或 None。"""
    if frame_bgr is None or template_bgr is None:
        return None
    _score, rect = templates.match_template(
        frame_bgr, template_bgr, threshold=threshold, use_gray=True
    )
    return rect


def is_avatar_yellow_at(
    frame_bgr: np.ndarray,
    rect: tuple[int, int, int, int],
    threshold: float = DEFAULT_YELLOW_THRESHOLD,
) -> bool:
    """判断整帧中指定头像矩形内部是否变黄；越界/空 ROI 返回 False。"""
    roi = _clip_inner_roi(frame_bgr, rect)
    if roi is None:
        return False
    return is_yellow(roi, threshold)


def observe_avatars(
    mode: str,
    frame_bgr: np.ndarray,
    selection: tuple[int, int, int, int] | None = None,
    template_bgr: np.ndarray | None = None,
    yellow_threshold: float = DEFAULT_YELLOW_THRESHOLD,
    boxed_match_threshold: float = DEFAULT_BOXED_MATCH_THRESHOLD,
    search_rect: tuple[int, int, int, int] | None = None,
) -> AvatarObservation:
    """按指定模式观测目标头像状态。"""
    if mode == "leader":
        avatars = detect_avatars(frame_bgr, yellow_threshold, search_rect)
        leader = find_leader(avatars)
        if leader is None:
            return AvatarObservation(False, False, "未找到队长头像")
        state = "闪烁中" if leader.is_yellow else "未闪烁"
        message = f"队长头像 黄色占比 {leader.yellow_ratio:.2f}（{state}）"
        return AvatarObservation(leader.is_yellow, True, message)

    if mode == "any":
        avatars = detect_avatars(frame_bgr, yellow_threshold, search_rect)
        if not avatars:
            return AvatarObservation(False, False, "未找到队伍头像")
        yellow_count = sum(1 for avatar in avatars if avatar.is_yellow)
        yellow_now = yellow_count > 0
        message = f"检测到 {len(avatars)} 个头像，{yellow_count} 个闪烁"
        return AvatarObservation(yellow_now, True, message)

    if mode == "boxed_template":
        if selection is None or template_bgr is None:
            return AvatarObservation(False, False, "未框选头像")
        rect = locate_by_template(frame_bgr, template_bgr, boxed_match_threshold)
        if rect is None:
            return AvatarObservation(False, False, "未定位到框选头像")
        yellow_now = is_avatar_yellow_at(frame_bgr, rect, yellow_threshold)
        state = "闪烁中" if yellow_now else "未闪烁"
        return AvatarObservation(yellow_now, True, f"框选头像{state}")

    if mode == "boxed_fixed":
        if selection is None:
            return AvatarObservation(False, False, "未框选头像")
        if frame_bgr is None or getattr(frame_bgr, "size", 0) == 0:
            return AvatarObservation(False, False, "框选区域超出画面")
        height, width = frame_bgr.shape[:2]
        x, y, w, h = (int(v) for v in selection)
        if w <= 0 or h <= 0 or x >= width or y >= height or x + w <= 0 or y + h <= 0:
            return AvatarObservation(False, False, "框选区域超出画面")
        yellow_now = is_avatar_yellow_at(frame_bgr, selection, yellow_threshold)
        state = "闪烁中" if yellow_now else "未闪烁"
        return AvatarObservation(yellow_now, True, f"框选头像{state}")

    return AvatarObservation(False, False, f"未知模式：{mode}")
