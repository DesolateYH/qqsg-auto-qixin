from pathlib import Path

import cv2
import pytest

from qqsg_qixin.vision.templates import load_template, match_template

IMAGES = Path(__file__).resolve().parents[1] / "docs" / "images"


def test_load_template_shape():
    tpl = load_template("qixin_label.png")
    assert tpl.shape == (34, 88, 3)


def test_load_missing_template_raises():
    with pytest.raises(FileNotFoundError):
        load_template("does_not_exist.png")


def test_label_template_matches_active_screenshot():
    img = cv2.imread(str(IMAGES / "exp-bonus-qixin-active.png"))
    tpl = load_template("qixin_label.png")
    score, rect = match_template(img, tpl, threshold=0.8)
    assert score > 0.99
    assert rect == (55, 160, 88, 34)
