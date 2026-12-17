"""模板加载与匹配工具。"""

from __future__ import annotations

from pathlib import Path
import sys

import cv2
import numpy as np

if getattr(sys, "frozen", False):
    # PyInstaller 单文件模式把 --add-data 资源解压到 _MEIPASS
    PROJECT_ROOT = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
else:
    PROJECT_ROOT = Path(__file__).resolve().parents[3]
TEMPLATES_DIR = PROJECT_ROOT / "assets" / "templates"


def load_template(name: str) -> np.ndarray:
    """加载 assets/templates 下的模板图（BGR）。"""
    path = Path(name)
    if not path.is_absolute():
        path = TEMPLATES_DIR / path
    if not path.exists():
        raise FileNotFoundError(f"Template not found: {path}")
    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f"Failed to read template: {path}")
    return img


def _best_match(
    image_bgr: np.ndarray, template_bgr: np.ndarray, use_gray: bool
) -> tuple[float, tuple[int, int] | None]:
    if image_bgr is None or template_bgr is None:
        return 0.0, None
    if image_bgr.size == 0 or template_bgr.size == 0:
        return 0.0, None
    img = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY) if use_gray else image_bgr
    tpl = cv2.cvtColor(template_bgr, cv2.COLOR_BGR2GRAY) if use_gray else template_bgr
    if img.shape[0] < tpl.shape[0] or img.shape[1] < tpl.shape[1]:
        return 0.0, None
    result = cv2.matchTemplate(img, tpl, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(result)
    return float(max_val), (int(max_loc[0]), int(max_loc[1]))


def match_template(
    image_bgr: np.ndarray,
    template_bgr: np.ndarray,
    threshold: float = 0.8,
    use_gray: bool = False,
) -> tuple[float, tuple[int, int, int, int] | None]:
    """匹配单个最佳位置，返回 (score, (x, y, w, h) | None)。"""
    score, loc = _best_match(image_bgr, template_bgr, use_gray)
    if loc is None or score < threshold:
        return score, None
    h, w = template_bgr.shape[:2]
    return score, (loc[0], loc[1], int(w), int(h))
