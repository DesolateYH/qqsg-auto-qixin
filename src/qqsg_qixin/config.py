"""配置数据与 JSON 持久化。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
import sys

if getattr(sys, "frozen", False):
    # 打包后的 exe：配置和运行数据放在 exe 同级目录
    PROJECT_ROOT = Path(sys.executable).resolve().parent
else:
    PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.json"
DEFAULT_TEMPLATE_PATH = PROJECT_ROOT / "data" / "selection_template.png"

MODES = ("leader", "any", "boxed_template", "boxed_fixed")

MODE_LABELS = {
    "leader": "队长头像",
    "any": "任意头像",
    "boxed_template": "框选+底图识别",
    "boxed_fixed": "框选+坐标定位",
}

BOXED_MODES = ("boxed_template", "boxed_fixed")


@dataclass
class AppConfig:
    mode: str = "leader"
    selection: tuple[int, int, int, int] | None = None
    poll_interval_ms: int = 150
    stop_grace_ms: int = 2000
    click_cooldown_ms: int = 1500
    yellow_threshold: float = 0.5
    boxed_match_threshold: float = 0.6
    qixin_match_threshold: float = 0.8

    def __post_init__(self) -> None:
        if self.mode not in MODES:
            self.mode = "leader"
        if self.selection is not None:
            x, y, w, h = self.selection
            self.selection = (int(x), int(y), int(w), int(h))

    def to_dict(self) -> dict:
        selection = None
        if self.selection is not None:
            x, y, w, h = self.selection
            selection = {"x": x, "y": y, "w": w, "h": h}
        return {
            "mode": self.mode,
            "selection": selection,
            "poll_interval_ms": self.poll_interval_ms,
            "stop_grace_ms": self.stop_grace_ms,
            "click_cooldown_ms": self.click_cooldown_ms,
            "yellow_threshold": self.yellow_threshold,
            "boxed_match_threshold": self.boxed_match_threshold,
            "qixin_match_threshold": self.qixin_match_threshold,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "AppConfig":
        selection = data.get("selection")
        sel_tuple = None
        if isinstance(selection, dict):
            try:
                sel_tuple = (
                    int(selection["x"]),
                    int(selection["y"]),
                    int(selection["w"]),
                    int(selection["h"]),
                )
            except (KeyError, TypeError, ValueError):
                sel_tuple = None
        defaults = cls()
        return cls(
            mode=data.get("mode", defaults.mode),
            selection=sel_tuple,
            poll_interval_ms=int(data.get("poll_interval_ms", defaults.poll_interval_ms)),
            stop_grace_ms=int(data.get("stop_grace_ms", defaults.stop_grace_ms)),
            click_cooldown_ms=int(data.get("click_cooldown_ms", defaults.click_cooldown_ms)),
            yellow_threshold=float(data.get("yellow_threshold", defaults.yellow_threshold)),
            boxed_match_threshold=float(
                data.get("boxed_match_threshold", defaults.boxed_match_threshold)
            ),
            qixin_match_threshold=float(
                data.get("qixin_match_threshold", defaults.qixin_match_threshold)
            ),
        )


def load_config(path: Path | str | None = None) -> AppConfig:
    cfg_path = Path(path) if path is not None else DEFAULT_CONFIG_PATH
    if not cfg_path.exists():
        return AppConfig()
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return AppConfig()
    if not isinstance(data, dict):
        return AppConfig()
    try:
        return AppConfig.from_dict(data)
    except (TypeError, ValueError):
        return AppConfig()


def save_config(cfg: AppConfig, path: Path | str | None = None) -> None:
    cfg_path = Path(path) if path is not None else DEFAULT_CONFIG_PATH
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(
        json.dumps(cfg.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
