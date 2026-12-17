"""全局热键管理（pynput 实现，回调通过 Qt 信号切回主线程）。"""

from __future__ import annotations

import time

from PySide6.QtCore import QObject, Signal


class HotkeyManager(QObject):
    """管理单个全局热键（默认 F9），触发时发出 toggled 信号。"""

    toggled = Signal()

    def __init__(self, hotkey: str = "<f9>", parent=None) -> None:
        super().__init__(parent)
        self._hotkey = hotkey
        self._listener = None

    @property
    def hotkey(self) -> str:
        return self._hotkey

    def _on_hotkey(self) -> None:
        self.toggled.emit()

    def start(self) -> bool:
        """启动全局热键监听；失败返回 False，不抛异常。"""
        if self._listener is not None:
            try:
                if self._listener.is_alive():
                    return True
            except Exception:
                pass
            self._listener = None

        try:
            from pynput import keyboard

            listener = keyboard.GlobalHotKeys({self._hotkey: self._on_hotkey})
            listener.start()
            # 监听线程若因钩子安装失败会很快退出，稍作检查以返回失败状态
            time.sleep(0.05)
            if not listener.is_alive():
                try:
                    listener.stop()
                except Exception:
                    pass
                return False
        except Exception:
            return False

        self._listener = listener
        return True

    def stop(self) -> None:
        """安全停止监听线程，可重复调用。"""
        listener = self._listener
        self._listener = None
        if listener is None:
            return
        try:
            listener.stop()
        except Exception:
            pass
        try:
            if listener.is_alive():
                listener.join(timeout=1.0)
        except Exception:
            pass
