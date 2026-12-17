"""程序入口：python -m qqsg_qixin。"""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from qqsg_qixin.ui.main_window import MainWindow


def main() -> int:
    smoke = "--smoke-test" in sys.argv
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    app.setApplicationName("QQ三国自动齐心")
    if smoke:
        # 打包后自检：确认模板资源可加载
        from qqsg_qixin.vision.templates import load_template

        load_template("qixin_label.png")
    window = MainWindow()
    window.show()
    if smoke:
        from PySide6.QtCore import QTimer

        QTimer.singleShot(800, window.close)
        QTimer.singleShot(1500, app.quit)
    return int(app.exec())


if __name__ == "__main__":
    raise SystemExit(main())
