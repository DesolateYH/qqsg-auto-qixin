# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 单文件打包配置（已裁剪不需要的 Qt/OpenCV 组件以减小体积、加快启动）。"""


a = Analysis(
    ['src/qqsg_qixin/__main__.py'],
    pathex=['src'],
    binaries=[],
    datas=[('assets/templates', 'assets/templates')],
    hiddenimports=['pynput.keyboard._win32', 'pynput.mouse._win32'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

# 本工具只需要 QtCore/QtGui/QtWidgets 与 OpenCV 图像处理，去掉以下用不到的大文件：
# - OpenCV 视频编解码 DLL（约 41MB）
# - PySide6 的 Qml/Quick/Pdf/Network/OpenGL/Svg/软渲染 OpenGL、翻译文件与无关插件
_EXCLUDE_PATTERNS = (
    'opencv_videoio_ffmpeg',
    'opengl32sw.dll',
    'Qt6Quick',
    'Qt6Qml',
    'Qt6OpenGL',
    'Qt6Pdf',
    'Qt6Network',
    'Qt6Svg',
    'Qt6VirtualKeyboard',
    'QtNetwork.pyd',
    'translations\\',
    'plugins\\tls\\',
    'plugins\\networkinformation\\',
    'plugins\\imageformats\\',
    'plugins\\iconengines\\',
    'plugins\\platforminputcontexts\\',
    'plugins\\platforms\\qdirect2d',
    'plugins\\platforms\\qoffscreen',
    'plugins\\platforms\\qminimal',
)


def _keep(entry):
    dest = entry[0].replace('/', '\\')
    return not any(p.lower() in dest.lower() for p in _EXCLUDE_PATTERNS)


a.binaries = [b for b in a.binaries if _keep(b)]
a.datas = [d for d in a.datas if _keep(d)]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='qqsg-auto-qixin',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
