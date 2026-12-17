# QQ三国自动开关齐心 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建 Windows 桌面工具：监控 QQ三国角色头像闪烁，自动点击经验加成面板上的齐心按钮开关齐心，支持 4 种头像目标模式、全屏框选、F9 全局热键和配置持久化。

**Architecture:** Python 包 `qqsg_qixin`（src 布局）。视觉层纯函数（OpenCV 模板匹配/颜色分析），状态机纯逻辑可单测，`MonitorWorker(QThread)` 串联截屏→识别→决策→Win32 点击，PySide6 主窗口与全屏框选遮罩负责交互。

**Tech Stack:** Python 3.12（`.venv`），PySide6，opencv-python，numpy，mss，pynput，pytest。

**Spec:** `docs/superpowers/specs/2026-12-18-qqsg-auto-qixin-design.md`

## Global Constraints

- 运行环境：Windows；Python 3.10+；所有路径使用 `pathlib.Path`。
- 图像帧统一为 OpenCV BGR `np.ndarray`；矩形统一用 `(x, y, w, h)` 屏幕坐标元组。
- 识别阈值默认值：`yellow_threshold=0.5`、`boxed_match_threshold=0.6`、`qixin_match_threshold=0.8`。
- 测试素材位于 `docs/images/`，模板位于 `assets/templates/`。
- 不自动打开/关闭经验加成面板；不引入 OCR / 深度学习依赖。
- 每个模块测试用 `.venv/Scripts/python.exe -m pytest` 运行，全部测试必须通过。

---

## 已完成（Task 0：基础与素材，主线程已完成）

- `requirements.txt`、`pyproject.toml`、`.gitignore`、`src/qqsg_qixin/__init__.py`、`src/qqsg_qixin/vision/__init__.py`、`src/qqsg_qixin/ui/__init__.py`
- `src/qqsg_qixin/config.py`：`AppConfig`、`load_config`、`save_config`、`MODES`、`MODE_LABELS`、`BOXED_MODES`、`DEFAULT_CONFIG_PATH`、`DEFAULT_TEMPLATE_PATH`
- `src/qqsg_qixin/capture.py`：`ScreenCapture.grab() -> np.ndarray`（BGR）
- `src/qqsg_qixin/vision/templates.py`：`load_template(name)`、`match_template(image, template, threshold=0.8, use_gray=False) -> (score, (x,y,w,h) | None)`
- `assets/templates/`：`qixin_label.png`（88×34）、`qixin_pause.png`（23×37）、`qixin_play.png`（23×37）、`qixin_clock.png`（22×36）
- `tests/conftest.py`、`tests/test_config.py`、`tests/test_templates.py`（7 passed）

---

### Task 1: 齐心面板识别（vision/qixin_panel.py）

**Files:**
- Create: `src/qqsg_qixin/vision/qixin_panel.py`
- Test: `tests/test_qixin_panel.py`

**Interfaces:**
- Consumes: `qqsg_qixin.vision.templates.load_template`, `match_template`
- Produces:
```python
QIXIN_STATE_LABELS = {"active": "开启中", "ready": "可启用", "cooldown": "CD 中", "unknown": "未找到面板"}

@dataclass
class QixinObservation:
    state: str                      # "active" | "ready" | "cooldown" | "unknown"
    button_center: tuple[int, int] | None
    score: float

def detect_qixin(frame_bgr: np.ndarray, threshold: float = 0.8) -> QixinObservation
```

**实现要点（已标定）：**
1. `match_template(frame, load_template("qixin_label.png"), threshold=threshold)`；未命中返回 `QixinObservation("unknown", None, score)`。
2. 标签位置 `(lx, ly)` → 按钮区域 `(lx+319, ly-1, 23, 37)`；按钮中心 `(lx+330, ly+17)`。
3. 按钮区域裁剪后转 HSV，取内部 `hsv[5:32, 3:20]` 的 meanS：`> 150` 为蓝底，否则 `cooldown`。
4. 蓝底时分别用 `qixin_pause.png`、`qixin_play.png` 在按钮区域做 `match_template`（threshold=0.0），分数高者为 `active` / `ready`。
5. 按钮区域越界时返回 unknown。

**测试：**
- `exp-bonus-qixin-active.png` → `active`，center ≈ `(385, 177)`（允许 ±2）。
- `exp-bonus-qixin-ready.png` → `ready`，center ≈ `(373, 181)`。
- `exp-bonus-qixin-cooldown-1/2/3.png` → `cooldown`。
- `game-window-full.png` / 空白图 → `unknown`，`button_center is None`。

---

### Task 2: 头像定位、队长识别与闪烁检测（vision/avatars.py）

**Files:**
- Create: `src/qqsg_qixin/vision/avatars.py`
- Test: `tests/test_avatars.py`

**Interfaces:**
```python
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

def yellow_ratio(roi_bgr: np.ndarray) -> float
def is_yellow(roi_bgr: np.ndarray, threshold: float = 0.5) -> bool
def detect_avatars(frame_bgr: np.ndarray, yellow_threshold: float = 0.5,
                   search_rect: tuple[int, int, int, int] | None = None) -> list[AvatarBox]
def find_leader(avatars: list[AvatarBox]) -> AvatarBox | None
def locate_by_template(frame_bgr: np.ndarray, template_bgr: np.ndarray,
                       threshold: float = 0.6) -> tuple[int, int, int, int] | None
def is_avatar_yellow_at(frame_bgr: np.ndarray, rect: tuple[int, int, int, int],
                        threshold: float = 0.5) -> bool
def observe_avatars(mode: str, frame_bgr: np.ndarray,
                    selection: tuple[int, int, int, int] | None = None,
                    template_bgr: np.ndarray | None = None,
                    yellow_threshold: float = 0.5,
                    boxed_match_threshold: float = 0.6,
                    search_rect: tuple[int, int, int, int] | None = None) -> AvatarObservation
```

**实现要点（已标定）：**
- `yellow_ratio(roi)`：转 HSV，掩码 `H∈[15,40], S≥80, V≥120`，返回掩码占比。
- `is_yellow(roi, threshold)`：`yellow_ratio(roi) >= threshold`（输入应为头像内部 ROI）。
- `detect_avatars`：
  - 搜索区域：`search_rect=(x,y,w,h)` 存在时限定在该矩形内；否则整帧左 25% 宽。
  - 绿色血条掩码：`G > 170 & R < 90 & B < 90`（在搜索区域内计算）；`connectedComponentsWithStats`；过滤 `40 <= w <= 150`、`2 <= h <= 10`、`area >= 100`。
  - 头像框：`x = bar_x - 41`, `y = bar_y - 24`, `w = 37`, `h = 40`（血条坐标需换算回整帧坐标）。
  - 队长：在区域 `(x+2 .. x+24, y-5 .. y+9)`（裁剪到帧边界内）统计金色像素 `R>170 & G>120 & B<90 & R-B>90`，数量 ≥ 15 为 True。
  - 黄色：对头像内部 `(x+4, y+4, 29, 32)`（裁剪到帧边界内）调用 `is_yellow`。
  - 按 y 排序返回。
- `locate_by_template`：灰度 `TM_CCOEFF_NORMED` 匹配（可直接调用 `templates.match_template(..., use_gray=True)`），返回 `(x, y, w, h)` 或 None。
- `is_avatar_yellow_at(frame, rect, threshold)`：内部 ROI `(x+4, y+4, w-8, h-8)` 裁剪到帧边界后 `is_yellow`；越界/空 ROI 返回 False。
- `observe_avatars(mode, ...)`：
  - `leader`：`detect_avatars` → `find_leader`；无队长 → `located=False, yellow_now=False, message="未找到队长头像"`；否则 `yellow_now=leader.is_yellow`，message 包含“队长头像”与黄色占比/是否闪烁。
  - `any`：`detect_avatars`；空 → `located=False, message="未找到队伍头像"`；否则 `yellow_now=any(a.is_yellow)`，message 包含头像数量与闪烁数量。
  - `boxed_template`：`selection` 或 `template_bgr` 为 None → `located=False, message="未框选头像"`；`locate_by_template(frame, template_bgr, boxed_match_threshold)` 找到矩形 → `yellow_now=is_avatar_yellow_at(frame, rect, yellow_threshold)`，`located=True`；找不到 → `located=False, message="未定位到框选头像"`。
  - `boxed_fixed`：`selection` 为 None → `located=False, message="未框选头像"`；矩形完全在帧外 → `located=False, message="框选区域超出画面"`；否则 `located=True, yellow_now=is_avatar_yellow_at(...)`。
  - 其他 mode → `located=False`。

**测试（用 docs/images）：**
- `is_yellow(avatar-1.png[20:49, 14:45])` 为 True；`is_yellow(avatar-2.png[12:44, 14:42])` 为 False。
- `detect_avatars(party-bar-normal.png)` → 2 个：rect `(22,25,37,40)` leader=True、rect `(22,67,37,40)` leader=False，均不黄。
- `detect_avatars(game-window-full.png)` → 2 个：rect `(0,368,37,40)` leader=True、rect `(0,410,37,40)` leader=False，均不黄。
- `observe_avatars("leader", game-window-full.png)` → located=True, yellow_now=False。
- `locate_by_template(game-window-full.png, party-bar-normal.png[67:107, 22:59])` → `(0,410,37,40)`。
- `observe_avatars("boxed_template", game-window-full.png, selection=(22,67,37,40), template_bgr=party-bar-normal.png[67:107,22:59])` → located=True, yellow_now=False。
- `observe_avatars("boxed_fixed", avatar-1.png, selection=(10,16,40,37))` → located=True, yellow_now=True。
- `observe_avatars("boxed_fixed", avatar-2.png, selection=(10,8,36,40))` → located=True, yellow_now=False。
- 未框选时 boxed 模式 located=False。

---

### Task 3: 状态机与后台监控线程（controller.py / worker.py）

**Files:**
- Create: `src/qqsg_qixin/controller.py`
- Create: `src/qqsg_qixin/worker.py`
- Test: `tests/test_controller.py`

**Interfaces（controller.py）：**
```python
class Action(str, Enum):
    NONE = "none"
    ENABLE = "enable"
    DISABLE = "disable"

@dataclass
class Decision:
    action: Action
    flashing: bool
    qixin_state: str
    reason: str

class ControlStateMachine:
    def __init__(self, stop_grace_ms: int = 2000, click_cooldown_ms: int = 1500) -> None: ...
    def reset(self) -> None: ...
    def step(self, now_ms: int, avatar_yellow: bool, qixin_state: str) -> Decision: ...
    def mark_clicked(self, now_ms: int) -> None: ...
```

**状态机逻辑：**
1. `avatar_yellow` 为 True → `last_yellow_ms = now_ms`，`flashing = True`。
2. 否则若 `last_yellow_ms is not None` 且 `now_ms - last_yellow_ms > stop_grace_ms` → `flashing = False`。
3. 若 `last_click_ms is not None` 且 `now_ms - last_click_ms < click_cooldown_ms` → `Action.NONE`（reason="点击冷却中"）。
4. `flashing and qixin_state == "ready"` → `Action.ENABLE`。
5. `not flashing and qixin_state == "active"` → `Action.DISABLE`。
6. 其他 → `Action.NONE`，reason 说明（如 "齐心 CD 中，等待" / "无需操作"）。
`mark_clicked(now_ms)` 设置 `last_click_ms = now_ms`。`reset()` 清空所有状态。

**Interfaces（worker.py）：**
```python
@dataclass
class StatusSnapshot:
    running: bool
    mode: str
    avatar_text: str
    qixin_text: str
    last_action_text: str

class MonitorWorker(QThread):
    status_changed = Signal(object)   # StatusSnapshot
    log_message = Signal(str)
    def __init__(self, config: AppConfig, selection_template: np.ndarray | None, parent=None) -> None: ...
    def stop(self) -> None: ...       # 设置停止事件并等待退出
    def run(self) -> None: ...
```

**worker.run() 每轮：**
- `frame = ScreenCapture().grab()`（异常捕获，限频日志，继续）。
- `hwnd = input_win.find_game_window()`；找不到 → 限频日志（5s 一次），更新 status（avatar_text="未找到游戏窗口"），`stop_event.wait(interval)` 后 continue。
- `search_rect = input_win.get_window_rect(hwnd)`（返回 `(left, top, w, h)` 或 None）。
- `obs = observe_avatars(config.mode, frame, config.selection, selection_template, config.yellow_threshold, config.boxed_match_threshold, search_rect=search_rect)`。
- `qobs = detect_qixin(frame, config.qixin_match_threshold)`。
- `decision = state_machine.step(now_ms, obs.yellow_now if obs.located else False, qobs.state)`。
- 若 `decision.action` 为 ENABLE/DISABLE 且 `qobs.button_center` 非空：
  - 若 `input_win.is_foreground(hwnd)` 或 `input_win.bring_to_foreground(hwnd)` 成功 → `input_win.click_at(*qobs.button_center)`；记录 `last_action_text = f"{HH:MM:SS} {'开启' if ENABLE else '关闭'}齐心 @ {center}"`，发日志。
  - 否则限频日志“无法切回游戏窗口，跳过点击”。
  - 无论成功失败都 `state_machine.mark_clicked(now_ms)` 以限频重试。
- 发送 `StatusSnapshot(running=True, mode=config.mode, avatar_text=obs.message, qixin_text=QIXIN_STATE_LABELS.get(qobs.state, qobs.state), last_action_text=...)`。
- 使用 `stop_event.wait(max(0, interval - elapsed))` 控制轮询间隔；`finally: capture.close()`；退出前发送 `running=False` 状态。

**测试：**
- 状态机：闪烁 + ready → ENABLE；闪烁 + cooldown → NONE；0.5s 正常间隙（stop_grace=2000）不触发 DISABLE；超过 grace 且 active → DISABLE；不闪烁 + ready → NONE；`mark_clicked` 后冷却期内不重复点击；reset 清空状态。
- worker：用 monkeypatch 替换 `ScreenCapture`、`observe_avatars`、`detect_qixin`、`input_win` 的函数，运行极短时间/单轮验证点击调用与信号（可选，但至少保证 `StatusSnapshot` 与 `MonitorWorker` 可导入）。

---

### Task 4: Win32 输入与全局热键（input_win.py / hotkey.py）

**Files:**
- Create: `src/qqsg_qixin/input_win.py`
- Create: `src/qqsg_qixin/hotkey.py`
- Test: `tests/test_input_win.py`

**Interfaces（input_win.py）：**
```python
GAME_WINDOW_KEYWORD = "QQ三国"

def window_title_matches(title: str, keyword: str = GAME_WINDOW_KEYWORD) -> bool
def find_game_window(keyword: str = GAME_WINDOW_KEYWORD) -> int | None
def is_foreground(hwnd: int) -> bool
def bring_to_foreground(hwnd: int) -> bool
def get_window_rect(hwnd: int) -> tuple[int, int, int, int] | None  # (left, top, width, height) 客户区
def click_at(x: int, y: int, restore_cursor: bool = True) -> bool
```

**实现要点：**
- 仅用 `ctypes` 调用 `user32`（不使用 pyautogui）。
- `find_game_window`：`EnumWindows` + `IsWindowVisible` + `GetWindowTextW`，标题包含关键字（忽略大小写）返回首个 hwnd；正确设置 `argtypes`/`restype` 以兼容 64 位。
- `is_foreground`：比较 `GetForegroundWindow()` 与 `GetAncestor(hwnd, GA_ROOT)`。
- `bring_to_foreground`：无效 hwnd 返回 False；`IsIconic` 时 `ShowWindow(hwnd, SW_RESTORE)`；`SetForegroundWindow`；若失败用 `AttachThreadInput` 附加前台线程后重试 `SetForegroundWindow` + `BringWindowToTop`；轮询最多 ~300ms 检查 `is_foreground`。
- `get_window_rect`：无效 hwnd 返回 None；`GetClientRect` + `ClientToScreen` 得到客户区 `(left, top, width, height)`。
- `click_at`：保存光标 → `SetCursorPos(x, y)` → 短暂延迟 → `mouse_event(LEFTDOWN)` → `mouse_event(LEFTUP)` → 若 `restore_cursor` 则恢复光标位置；返回 True/False。

**Interfaces（hotkey.py）：**
```python
class HotkeyManager(QObject):
    toggled = Signal()
    def __init__(self, hotkey: str = "<f9>", parent=None) -> None: ...
    def start(self) -> bool: ...   # 启动 pynput GlobalHotKeys；失败返回 False
    def stop(self) -> None: ...
```

**测试：**
- `window_title_matches("QQ三国1.0Beta83Build44 群雄逐鹿 4线")` True；不相关标题 False。
- 无效 hwnd：`is_foreground(0)` False、`bring_to_foreground(0)` False、`get_window_rect(0)` None。
- `HotkeyManager` 可实例化；`start()` 不抛异常（返回 bool），`stop()` 安全。
- 不实际移动鼠标/点击真实游戏。

---

### Task 5: 界面与入口（ui/main_window.py / ui/region_selector.py / __main__.py）

**Files:**
- Create: `src/qqsg_qixin/ui/region_selector.py`
- Create: `src/qqsg_qixin/ui/main_window.py`
- Create: `src/qqsg_qixin/__main__.py`
- Test: `tests/test_ui_smoke.py`

**Interfaces：**
```python
class RegionSelector(QWidget):
    selected = Signal(object)  # (x, y, w, h) | None
    def start(self) -> None: ...

class MainWindow(QMainWindow):
    def __init__(self, config_path: Path | str | None = None, parent=None) -> None: ...
    # 测试可访问属性：mode_radios: dict[str, QRadioButton], select_button: QPushButton,
    # start_button: QPushButton, avatar_label, qixin_label, action_label, log_view: QPlainTextEdit
    def _toggle_monitoring(self) -> None: ...
    def closeEvent(self, event) -> None: ...
```

**RegionSelector：**
- 无边框、置顶、半透明黑色遮罩，覆盖整个虚拟桌面（`QGuiApplication.screens()` 的 union geometry），十字光标。
- 鼠标按下记录起点，拖动绘制选区矩形，松开若宽高均 ≥ 10 则 `selected.emit((x,y,w,h))` 并关闭；Esc 或右键取消 `selected.emit(None)` 并关闭。

**MainWindow：**
- 标题“QQ三国自动齐心”；窗口内包含：
  - 4 个模式 `QRadioButton`（来自 `MODE_LABELS`，默认读取配置）。
  - “框选头像”按钮：仅 `mode in BOXED_MODES` 时启用；点击后隐藏主窗口并启动 `RegionSelector`，选完恢复显示；保存 `config.selection`；模式 `boxed_template` 时立即从当前屏幕裁剪保存到 `DEFAULT_TEMPLATE_PATH`（`data/selection_template.png`），并写 `config.json`。
  - “开始监控 / 停止监控”按钮；模式为框选类且无 selection 时不允许开始（日志提示）。
  - 状态标签：`avatar_label`、`qixin_label`、`action_label`（最近一次点击）。
  - 日志 `QPlainTextEdit`（只读，最多 300 行）。
  - F9 全局热键（`HotkeyManager`），连接 `toggled` → `_toggle_monitoring`；启动失败写日志警告。
  - 监控运行时创建 `MonitorWorker(config, template)`，连接 `status_changed` / `log_message` 信号更新界面；停止时调用 `worker.stop()`。
  - 切换模式/框选后更新配置并保存 `config.json`；模式 3 启动时从 `DEFAULT_TEMPLATE_PATH` 读取模板（缺失则日志提示重新框选）。
  - `closeEvent`：停止 worker、hotkey、保存配置、接受关闭。
- `__main__.py`：`main()` 创建 `QApplication`、`MainWindow`、show、`app.exec()`；`if __name__ == "__main__": raise SystemExit(main())`。

**测试（QT_QPA_PLATFORM=offscreen）：**
- 创建 `MainWindow(config_path=tmp_path/"config.json")` 不报错；`mode_radios` 有 4 项；默认 leader 选中；`select_button` 在 leader/any 模式禁用、boxed 模式启用；点击 `start_button` 无 selection 的 boxed 模式不启动。
- `RegionSelector` 可实例化；`__main__` 可导入。

---

### Task 6: 集成验证与文档（主线程）

- 运行完整 `pytest`。
- 离屏启动 UI 冒烟（`QT_QPA_PLATFORM=offscreen`）。
- 更新 `README.md`：功能、安装（`.venv` / `pip install -e .`）、运行方式、4 种模式说明、F9、框选流程、配置说明、素材与测试。
- 检查 `git status`，确认未跟踪的运行数据（`config.json`、`data/`）被 `.gitignore` 忽略。
