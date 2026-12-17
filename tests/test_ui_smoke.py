"""UI 冒烟测试（QT_QPA_PLATFORM=offscreen）。"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from qqsg_qixin.config import MODE_LABELS, MODES, load_config  # noqa: E402
from qqsg_qixin.ui.main_window import MainWindow  # noqa: E402
from qqsg_qixin.ui.region_selector import RegionSelector  # noqa: E402


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


@pytest.fixture
def window(qapp, tmp_path):
    win = MainWindow(config_path=tmp_path / "config.json")
    yield win
    win.close()
    qapp.processEvents()


def test_main_window_has_four_mode_radios(window):
    assert len(window.mode_radios) == 4
    assert set(window.mode_radios.keys()) == set(MODES)
    for mode, radio in window.mode_radios.items():
        assert radio.text() == MODE_LABELS[mode]
    assert window.mode_radios["leader"].isChecked()
    assert window.start_button.text() == "开始监控"


def test_select_button_enabled_only_for_boxed_modes(window):
    assert not window.select_button.isEnabled()

    window.mode_radios["any"].setChecked(True)
    assert not window.select_button.isEnabled()

    window.mode_radios["boxed_template"].setChecked(True)
    assert window.select_button.isEnabled()

    window.mode_radios["boxed_fixed"].setChecked(True)
    assert window.select_button.isEnabled()

    window.mode_radios["leader"].setChecked(True)
    assert not window.select_button.isEnabled()


def test_mode_switch_persists_config(qapp, tmp_path):
    config_path = tmp_path / "config.json"
    win = MainWindow(config_path=config_path)
    try:
        win.mode_radios["boxed_fixed"].setChecked(True)
        assert load_config(config_path).mode == "boxed_fixed"
    finally:
        win.close()
        qapp.processEvents()


def test_boxed_mode_without_selection_refuses_start(window):
    window.mode_radios["boxed_template"].setChecked(True)
    window.start_button.click()
    assert window._worker is None
    assert window.start_button.text() == "开始监控"
    assert "框选" in window.log_view.toPlainText()

    window.mode_radios["boxed_fixed"].setChecked(True)
    window.start_button.click()
    assert window._worker is None
    assert window.start_button.text() == "开始监控"


def test_region_selector_instantiable(qapp):
    selector = RegionSelector()
    try:
        assert selector is not None
        assert selector.selected is not None
    finally:
        selector.close()
        qapp.processEvents()


def test_main_module_importable():
    import qqsg_qixin.__main__ as entry

    assert callable(entry.main)
