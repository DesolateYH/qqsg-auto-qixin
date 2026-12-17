"""全屏半透明框选遮罩。"""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget

MIN_SELECTION_SIZE = 10


class RegionSelector(QWidget):
    """覆盖整个虚拟桌面的半透明遮罩，拖拽选择屏幕矩形。

    selected 信号携带全局屏幕坐标 (x, y, w, h)，取消时为 None。
    """

    selected = Signal(object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        self.setCursor(QCursor(Qt.CursorShape.CrossCursor))
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)

        self._origin: QPoint | None = None
        self._current: QPoint | None = None
        self._dragging = False
        self._finished = False

    # ------------------------------------------------------------------ public
    def start(self) -> None:
        """显示遮罩并开始框选。"""
        self._origin = None
        self._current = None
        self._dragging = False
        self._finished = False
        self.setGeometry(self._virtual_geometry())
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus(Qt.FocusReason.ActiveWindowFocusReason)
        try:
            self.grabKeyboard()
        except Exception:
            pass
        self.update()

    # ----------------------------------------------------------------- helpers
    @staticmethod
    def _virtual_geometry() -> QRect:
        rect = QRect()
        for screen in QGuiApplication.screens():
            rect = rect.united(screen.geometry())
        if rect.isNull() or rect.isEmpty():
            primary = QGuiApplication.primaryScreen()
            if primary is not None:
                rect = primary.geometry()
            else:
                rect = QRect(0, 0, 1920, 1080)
        return rect

    @staticmethod
    def _event_global_pos(event) -> QPoint:
        if hasattr(event, "globalPosition"):
            return event.globalPosition().toPoint()
        return QCursor.pos()

    def _selection_rect(self) -> QRect | None:
        if self._origin is None or self._current is None:
            return None
        x = min(self._origin.x(), self._current.x())
        y = min(self._origin.y(), self._current.y())
        w = abs(self._current.x() - self._origin.x())
        h = abs(self._current.y() - self._origin.y())
        return QRect(x, y, w, h)

    def _finish(self, result: tuple[int, int, int, int] | None) -> None:
        if self._finished:
            return
        self._finished = True
        self._dragging = False
        self._origin = None
        self._current = None
        try:
            self.releaseKeyboard()
        except Exception:
            pass
        self.close()
        self.selected.emit(result)

    def _cancel(self) -> None:
        self._finish(None)

    # ------------------------------------------------------------------ events
    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 120))

        rect = self._selection_rect()
        if rect is not None and rect.width() > 0 and rect.height() > 0:
            top_left = self.mapFromGlobal(rect.topLeft())
            local = QRect(top_left, rect.size())
            painter.fillRect(local, QColor(80, 200, 120, 50))
            pen = QPen(QColor(80, 230, 140), 2)
            painter.setPen(pen)
            painter.drawRect(local)
        painter.end()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            pos = self._event_global_pos(event)
            self._origin = pos
            self._current = pos
            self._dragging = True
            self.update()
            event.accept()
        elif event.button() == Qt.MouseButton.RightButton:
            event.accept()
            self._cancel()
        else:
            event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._dragging and self._origin is not None:
            self._current = self._event_global_pos(event)
            self.update()
        event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.RightButton:
            event.accept()
            self._cancel()
            return
        if event.button() != Qt.MouseButton.LeftButton or not self._dragging:
            event.accept()
            return
        self._dragging = False
        end = self._event_global_pos(event)
        origin = self._origin if self._origin is not None else end
        self._origin = None
        self._current = None
        x = min(origin.x(), end.x())
        y = min(origin.y(), end.y())
        w = abs(end.x() - origin.x())
        h = abs(end.y() - origin.y())
        if w >= MIN_SELECTION_SIZE and h >= MIN_SELECTION_SIZE:
            self._finish((x, y, w, h))
        else:
            self._finish(None)
        event.accept()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            event.accept()
            self._cancel()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event) -> None:  # noqa: N802
        try:
            self.releaseKeyboard()
        except Exception:
            pass
        if not self._finished:
            # 被外部关闭（如 Alt+F4）时也通知调用方恢复窗口。
            self._finished = True
            self._dragging = False
            self._origin = None
            self._current = None
            self.selected.emit(None)
        event.accept()
