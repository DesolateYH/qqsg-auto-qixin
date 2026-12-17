"""控制窗口。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from qqsg_qixin.capture import ScreenCapture
from qqsg_qixin.config import (
    BOXED_MODES,
    DEFAULT_TEMPLATE_PATH,
    MODE_LABELS,
    MODES,
    AppConfig,
    load_config,
    save_config,
)
from qqsg_qixin.hotkey import HotkeyManager
from qqsg_qixin.ui.region_selector import RegionSelector
from qqsg_qixin.worker import MonitorWorker, StatusSnapshot

MAX_LOG_LINES = 300
MIN_SELECTION_SIZE = 10


def _read_image(path: Path) -> np.ndarray | None:
    """读取 BGR 图像，兼容非 ASCII 路径。"""
    try:
        if not path.exists():
            return None
        data = np.fromfile(str(path), dtype=np.uint8)
        if data.size == 0:
            return None
        img = cv2.imdecode(data, cv2.IMREAD_COLOR)
        return img
    except Exception:
        return None


def _write_image(path: Path, image: np.ndarray) -> bool:
    """写出 BGR 图像（PNG），兼容非 ASCII 路径。"""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        ok, buf = cv2.imencode(".png", image)
        if not ok:
            return False
        path.write_bytes(buf.tobytes())
        return True
    except Exception:
        return False


class MainWindow(QMainWindow):
    def __init__(self, config_path: Path | str | None = None, parent=None) -> None:
        super().__init__(parent)
        self._config_path = (
            Path(config_path) if config_path is not None else None
        )
        self.config: AppConfig = load_config(self._config_path)
        self._worker: MonitorWorker | None = None
        self._selector: RegionSelector | None = None
        self._hotkey: HotkeyManager | None = None
        self._closing = False

        self.setWindowTitle("QQ三国自动齐心")
        self.resize(640, 540)
        self._build_ui()
        self._update_mode_ui()
        self._start_hotkey()

    # ------------------------------------------------------------------ UI 构建
    def _build_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)
        root = QVBoxLayout(central)

        # 模式选择
        mode_group = QGroupBox("目标模式", central)
        mode_layout = QHBoxLayout(mode_group)
        self.mode_radios: dict[str, QRadioButton] = {}
        self._mode_group = QButtonGroup(self)
        self._mode_group.setExclusive(True)
        for mode in MODES:
            radio = QRadioButton(MODE_LABELS[mode], mode_group)
            radio.setChecked(mode == self.config.mode)
            radio.toggled.connect(
                lambda checked, m=mode: self._on_mode_toggled(m, checked)
            )
            self._mode_group.addButton(radio)
            self.mode_radios[mode] = radio
            mode_layout.addWidget(radio)
        mode_layout.addStretch(1)
        root.addWidget(mode_group)

        # 操作按钮
        buttons = QHBoxLayout()
        self.select_button = QPushButton("框选头像", central)
        self.select_button.clicked.connect(self._start_selection)
        self.start_button = QPushButton("开始监控", central)
        self.start_button.clicked.connect(self._toggle_monitoring)
        buttons.addWidget(self.select_button)
        buttons.addWidget(self.start_button)
        buttons.addStretch(1)
        root.addLayout(buttons)

        # 状态显示
        status_group = QGroupBox("状态", central)
        form = QFormLayout(status_group)
        self.running_label = QLabel("已停止", status_group)
        self.mode_label = QLabel(
            MODE_LABELS.get(self.config.mode, self.config.mode), status_group
        )
        self.avatar_label = QLabel("未开始", status_group)
        self.qixin_label = QLabel("未开始", status_group)
        self.action_label = QLabel("暂无", status_group)
        for label in (
            self.running_label,
            self.mode_label,
            self.avatar_label,
            self.qixin_label,
            self.action_label,
        ):
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            label.setWordWrap(True)
        form.addRow("运行状态：", self.running_label)
        form.addRow("当前模式：", self.mode_label)
        form.addRow("目标头像：", self.avatar_label)
        form.addRow("齐心状态：", self.qixin_label)
        form.addRow("最近动作：", self.action_label)
        root.addWidget(status_group)

        # 日志
        log_group = QGroupBox("日志", central)
        log_layout = QVBoxLayout(log_group)
        self.log_view = QPlainTextEdit(log_group)
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(MAX_LOG_LINES)
        log_layout.addWidget(self.log_view)
        root.addWidget(log_group, 1)

    # ------------------------------------------------------------------ 热键
    def _start_hotkey(self) -> None:
        try:
            self._hotkey = HotkeyManager()
            self._hotkey.toggled.connect(self._toggle_monitoring)
            ok = self._hotkey.start()
        except Exception as exc:  # noqa: BLE001
            self._hotkey = None
            ok = False
            self._append_log(f"警告：全局热键 F9 注册失败（{exc}），仍可使用按钮操作")
            return
        if ok:
            self._append_log("全局热键 F9 已注册：开始/停止监控")
        else:
            self._append_log("警告：全局热键 F9 注册失败，仍可使用按钮操作")

    # ------------------------------------------------------------------ 配置
    def _save_config_safe(self) -> None:
        try:
            save_config(self.config, self._config_path)
        except Exception as exc:  # noqa: BLE001
            self._append_log(f"保存配置失败：{exc}")

    def _selected_mode(self) -> str:
        for mode, radio in self.mode_radios.items():
            if radio.isChecked():
                return mode
        return self.config.mode

    def _on_mode_toggled(self, mode: str, checked: bool) -> None:
        if not checked or mode == self.config.mode:
            return
        self.config.mode = mode
        self._save_config_safe()
        self._update_mode_ui()
        self._append_log(f"已切换模式：{MODE_LABELS.get(mode, mode)}")

    def _update_mode_ui(self) -> None:
        self.select_button.setEnabled(self.config.mode in BOXED_MODES)
        self.mode_label.setText(MODE_LABELS.get(self.config.mode, self.config.mode))

    # ------------------------------------------------------------------ 框选
    def _start_selection(self) -> None:
        if self._closing:
            return
        if self._worker is not None and self._worker.isRunning():
            self._append_log("监控运行中，请先停止监控后再框选头像")
            return
        if self._selector is not None:
            try:
                self._selector.close()
            except Exception:
                pass
            self._selector = None
        self.hide()
        selector = RegionSelector()
        selector.selected.connect(self._on_region_selected)
        self._selector = selector
        selector.start()

    def _on_region_selected(self, rect) -> None:
        selector = self._selector
        self._selector = None
        if selector is not None:
            try:
                selector.deleteLater()
            except Exception:
                pass
        if self._closing:
            return
        self.show()
        self.raise_()
        self.activateWindow()
        if rect is None:
            self._append_log("已取消框选")
            return
        try:
            x, y, w, h = (int(v) for v in rect)
        except (TypeError, ValueError):
            self._append_log("框选结果无效，请重新框选")
            return
        if w < MIN_SELECTION_SIZE or h < MIN_SELECTION_SIZE:
            self._append_log("框选区域过小（宽高需不小于 10px），请重新框选")
            return
        self.config.selection = (x, y, w, h)
        self._save_config_safe()
        self._append_log(f"已框选头像区域：x={x}, y={y}, w={w}, h={h}")
        if self.config.mode == "boxed_template":
            self._save_selection_template(x, y, w, h)

    def _save_selection_template(self, x: int, y: int, w: int, h: int) -> None:
        capture = ScreenCapture()
        try:
            frame = capture.grab()
            if frame is None or frame.size == 0:
                self._append_log("截屏失败，无法保存底图模板，请重新框选")
                return
            frame_h, frame_w = frame.shape[:2]
            x0 = max(0, x)
            y0 = max(0, y)
            x1 = min(frame_w, x + w)
            y1 = min(frame_h, y + h)
            if x1 <= x0 or y1 <= y0:
                self._append_log("框选区域超出屏幕范围，无法保存底图模板，请重新框选")
                return
            crop = frame[y0:y1, x0:x1]
            if _write_image(DEFAULT_TEMPLATE_PATH, crop):
                self._append_log(f"已保存底图模板：{DEFAULT_TEMPLATE_PATH}")
            else:
                self._append_log("保存底图模板失败，请重新框选")
        except Exception as exc:  # noqa: BLE001
            self._append_log(f"保存底图模板失败（{exc}），请重新框选")
        finally:
            try:
                capture.close()
            except Exception:
                pass

    # ------------------------------------------------------------------ 监控
    def _toggle_monitoring(self) -> None:
        if self._closing:
            return
        if self._worker is not None and self._worker.isRunning():
            self._stop_worker()
        else:
            self._start_monitoring()

    def _start_monitoring(self) -> None:
        mode = self.config.mode
        if mode in BOXED_MODES and self.config.selection is None:
            self._append_log("请先点击“框选头像”框选目标区域后再开始监控")
            return

        template: np.ndarray | None = None
        if mode == "boxed_template":
            if not DEFAULT_TEMPLATE_PATH.exists():
                self._append_log(
                    f"未找到底图模板（{DEFAULT_TEMPLATE_PATH}），请重新框选头像"
                )
                return
            template = _read_image(DEFAULT_TEMPLATE_PATH)
            if template is None:
                self._append_log("底图模板读取失败，请重新框选头像")
                return

        # 清理已结束但尚未释放的旧 worker
        if self._worker is not None:
            stale = self._worker
            self._worker = None
            self._detach_worker(stale)
            try:
                stale.stop()
            except Exception:
                pass
            try:
                stale.deleteLater()
            except Exception:
                pass

        try:
            worker = MonitorWorker(self.config, template)
            worker.status_changed.connect(self._on_status)
            worker.log_message.connect(self._on_worker_log)
        except Exception as exc:  # noqa: BLE001
            self._append_log(f"创建监控线程失败：{exc}")
            return

        self._worker = worker
        try:
            worker.start()
        except Exception as exc:  # noqa: BLE001
            self._detach_worker(worker)
            self._worker = None
            self._append_log(f"启动监控失败：{exc}")
            return
        self._set_running_ui(True)
        self._append_log(f"开始监控（模式：{MODE_LABELS.get(mode, mode)}）")

    def _stop_worker(self, write_log: bool = True) -> None:
        worker = self._worker
        self._worker = None
        if worker is not None:
            self._detach_worker(worker)
            try:
                worker.stop()
            except Exception:
                try:
                    if worker.isRunning():
                        worker.wait(2000)
                except Exception:
                    pass
            try:
                worker.deleteLater()
            except Exception:
                pass
        self._set_running_ui(False)
        if write_log:
            self._append_log("已停止监控")

    def _detach_worker(self, worker: MonitorWorker) -> None:
        for signal, slot in (
            (worker.status_changed, self._on_status),
            (worker.log_message, self._on_worker_log),
        ):
            try:
                signal.disconnect(slot)
            except (RuntimeError, TypeError):
                pass

    def _set_running_ui(self, running: bool) -> None:
        try:
            self.start_button.setText("停止监控" if running else "开始监控")
            self.running_label.setText("运行中" if running else "已停止")
        except RuntimeError:
            pass

    def _on_status(self, snapshot: StatusSnapshot) -> None:
        if self._closing:
            return
        try:
            self.running_label.setText("运行中" if snapshot.running else "已停止")
            self.mode_label.setText(
                MODE_LABELS.get(snapshot.mode, snapshot.mode or self.config.mode)
            )
            self.avatar_label.setText(snapshot.avatar_text or "-")
            self.qixin_label.setText(snapshot.qixin_text or "-")
            self.action_label.setText(snapshot.last_action_text or "暂无")
            if not snapshot.running:
                self.start_button.setText("开始监控")
        except RuntimeError:
            # 控件可能已销毁，安全忽略。
            pass

    def _on_worker_log(self, message: str) -> None:
        if self._closing:
            return
        self._append_log(message)

    # ------------------------------------------------------------------ 日志
    def _append_log(self, message: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        try:
            self.log_view.appendPlainText(f"[{timestamp}] {message}")
        except RuntimeError:
            pass

    # ------------------------------------------------------------------ 关闭
    def closeEvent(self, event) -> None:  # noqa: N802
        self._closing = True
        if self._hotkey is not None:
            try:
                self._hotkey.stop()
            except Exception:
                pass
            self._hotkey = None
        if self._selector is not None:
            selector = self._selector
            self._selector = None
            try:
                selector.close()
                selector.deleteLater()
            except Exception:
                pass
        self._stop_worker(write_log=False)
        self._save_config_safe()
        event.accept()
