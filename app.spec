# -*- mode: python ; coding: utf-8 -*-
"""
AttentionManager 打包配置
用法： pyinstaller app.spec
产物： dist/AttentionManager/AttentionManager.exe（onedir，绿色免安装）
"""
a = Analysis(
    ['launcher.py'],          # 入口：桌面启动器（Flask + pywebview）
    pathex=['F:\\注意力软件\\p1', 'F:\\注意力软件\\p1\\vendor'],
    binaries=[],
    datas=[
        # 静态资源打包进 _internal，运行时由 sys._MEIPASS 定位
        ('templates', 'templates'),
        ('static', 'static'),
    ],
    hiddenimports=[
        # 各模块路由
        'pomodoro.routes',
        'video.routes',
        'monitor.routes',
        # 运行期动态导入的三方库
        'bilibili_api',
        'psutil',
        'webview',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # 不打包数据库 data/app.db（也不是 Python 模块）。
    # 数据库不放在 datas 里，启动时 init_db() 会在 exe 同目录 data\ 下自动生成空库。
    excludes=[],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='AttentionManager',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,            # 关键：打包后不显示黑窗
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='AttentionManager',
)