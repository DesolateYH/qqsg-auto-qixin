"""整屏截屏封装。"""

from __future__ import annotations

import threading

import numpy as np


class ScreenCapture:
    """使用 mss 抓取主屏图像，返回 BGR uint8 数组。

    mss 实例绑定线程，这里用 threading.local 保证后台线程安全。
    """

    def __init__(self) -> None:
        self._local = threading.local()

    def _get_sct(self):
        import mss

        sct = getattr(self._local, "sct", None)
        if sct is None:
            sct = mss.mss()
            self._local.sct = sct
        return sct

    def grab(self) -> np.ndarray:
        sct = self._get_sct()
        monitor = sct.monitors[1]
        shot = sct.grab(monitor)
        frame = np.asarray(shot)
        if frame.ndim == 3 and frame.shape[2] >= 3:
            return frame[:, :, :3].copy()
        return frame.copy()

    def close(self) -> None:
        sct = getattr(self._local, "sct", None)
        if sct is not None:
            try:
                sct.close()
            except Exception:
                pass
            self._local.sct = None
