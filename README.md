# qqsg-auto-qixin

QQ三国自动开关齐心桌面工具：监控角色头像是否闪烁变黄，自动点击“经验加成”面板上的齐心按钮开启/关闭齐心。

## 功能

- **4 种目标头像模式**（主窗口可切换，默认队长头像）：
  1. **队长头像**：自动定位左侧队伍头像栏，通过左上角金色小旗识别队长，只监控队长头像。
  2. **任意头像**：监控所有队伍头像，任意头像闪烁即视为闪烁中。
  3. **框选+底图识别**：点击“框选头像”框选目标头像，保存头像图像作为模板，每轮模板匹配动态定位后判断是否变黄（适合队伍会重排的情况）。
  4. **框选+坐标定位**：框选后按固定屏幕坐标采样判断是否变黄（最快，但窗口移动/队伍重排会失效）。
- **自动开关齐心**：
  - 目标头像闪烁中 + 齐心“可启用” → 点击开启。
  - 目标头像停止闪烁 + 齐心“开启中” → 点击关闭。
  - 齐心 CD 中无法启用时不点击，等待 CD 结束。
  - 点击前自动把 QQ三国窗口切回前台，点击后恢复鼠标位置。
- **控制窗口**：模式切换、框选头像、开始/停止监控、实时状态（目标头像/齐心状态/最近点击）与日志。
- **全局热键**：F9 在游戏内随时开始/停止监控。
- **配置持久化**：`config.json` 保存模式、框选区域与阈值。

> 使用前请手动打开游戏内的“经验加成”面板并保持打开，脚本只负责点击面板上的齐心按钮。
>
> 注意：当前按主显示器物理像素工作，请把游戏窗口放在主显示器（当前主屏 1920×1080）上；多显示器/高 DPI 缩放暂未适配。如果头像正常状态也偏黄导致误判，可在 `config.json` 中调高 `yellow_threshold`（默认 0.5）。

## 安装

需要 Windows 和 Python 3.10+。项目已带 `.venv` 虚拟环境（Python 3.12）：

```bash
# 如果 .venv 不存在，重新创建：
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
.venv/Scripts/python.exe -m pip install -e .
```

## 运行

```bash
.venv/Scripts/python.exe -m qqsg_qixin
```

或在安装后直接运行：

```bash
.venv/Scripts/qqsg-auto-qixin.exe
```

使用步骤：

1. 启动工具，选择头像模式。
2. 模式 3/4 需先点击“框选头像”，在全屏遮罩上拖拽框选目标头像（Esc 取消）。
3. 进入游戏，手动打开“经验加成”面板并保持打开。
4. 点击“开始监控”或按 F9；再按 F9 / 点击“停止监控”结束。
5. 如果游戏以管理员权限运行，工具也需要以管理员权限运行，否则模拟点击可能无效。

## 齐心状态识别说明

| 状态 | 按钮外观 | 脚本动作 |
|---|---|---|
| 开启中 `active` | 蓝底暂停图标 `\|\|` | 头像停止闪烁时点击关闭 |
| 可启用 `ready` | 蓝底播放图标 `▶` | 头像闪烁时点击开启 |
| CD 中 `cooldown` | 灰底时钟图标 | 不点击，等待 |
| 未找到 `unknown` | 未找到面板/按钮 | 不点击，限频记录日志 |

## 配置

`config.json`（运行后生成，已加入 `.gitignore`）：

```json
{
  "mode": "leader",
  "selection": {"x": 0, "y": 0, "w": 0, "h": 0},
  "poll_interval_ms": 150,
  "stop_grace_ms": 2000,
  "click_cooldown_ms": 1500,
  "yellow_threshold": 0.5,
  "boxed_match_threshold": 0.6,
  "qixin_match_threshold": 0.8
}
```

- `mode`：`leader` / `any` / `boxed_template` / `boxed_fixed`
- `selection`：框选的头像屏幕矩形（模式 3/4）
- `stop_grace_ms`：连续多久没有检测到黄色才判定“停止闪烁”（需大于闪烁周期 0.5s 的正常间隙）
- `click_cooldown_ms`：点击后的冷却时间，防止连点

## 打包 exe

已提供单文件可执行程序（也可从 GitHub Releases 下载）：

```
dist/qqsg-auto-qixin.exe
```

- 约 68MB，单文件绿色版；运行时会在 exe 同级目录生成 `config.json` 和 `data/selection_template.png`。
- 单文件模式首次启动需要解压运行文件，约 10–15 秒，请耐心等待。
- 重新打包：

```bash
.venv/Scripts/python.exe -m pip install pyinstaller
.venv/Scripts/pyinstaller.exe --noconfirm --clean qqsg-auto-qixin.spec
```

- 打包后自检：

```bash
dist/qqsg-auto-qixin.exe --smoke-test
```

## 测试

```bash
.venv/Scripts/python.exe -m pytest -q
```

离线测试使用 `docs/images/` 中的截图素材和 `assets/templates/` 中的模板，不需要启动游戏。界面冒烟测试使用 `QT_QPA_PLATFORM=offscreen`。

## 项目结构

```
src/qqsg_qixin/
├── __main__.py            # 程序入口
├── config.py              # 配置读写
├── capture.py             # mss 整屏截屏
├── controller.py          # 状态机
├── worker.py              # 后台监控线程
├── input_win.py           # Win32 窗口切换与鼠标点击
├── hotkey.py              # F9 全局热键
├── vision/
│   ├── templates.py       # 模板加载与匹配
│   ├── qixin_panel.py     # 齐心按钮定位与三态识别
│   └── avatars.py         # 头像定位、队长识别、闪烁检测
└── ui/
    ├── main_window.py     # 控制窗口
    └── region_selector.py # 全屏框选遮罩
assets/templates/          # 模板图
docs/images/               # 需求截图素材
docs/superpowers/          # 设计文档与实现计划
tests/                     # pytest 测试
```

## 素材说明（docs/images）

| 文件 | 界面状态 |
|---|---|
| `exp-bonus-qixin-active.png` | 经验加成面板：齐心开启中（蓝底暂停图标 `\|\|`） |
| `exp-bonus-qixin-ready.png` | 经验加成面板：齐心可启用（蓝底播放图标 `▶`） |
| `exp-bonus-qixin-cooldown-1.png` | 经验加成面板：齐心 CD 中（灰底时钟图标，无法启用） |
| `exp-bonus-qixin-cooldown-2.png` | 经验加成面板：齐心 CD 中（灰底带进度时钟，无法启用） |
| `exp-bonus-qixin-cooldown-3.png` | 经验加成面板：齐心 CD 中（灰底时钟图标，无法启用） |
| `avatar-1.png` | 角色头像：闪烁变黄状态（带队长小旗） |
| `avatar-2.png` | 角色头像：正常状态（带队长小旗） |
| `party-bar-normal.png` | 队伍头像栏：队长 + 普通队员，均未闪烁 |
| `game-window-full.png` | 完整游戏窗口截图（1284×988） |

## 开源协议

[MIT License](LICENSE)

