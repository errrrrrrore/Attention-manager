"""
桌面启动器 —— 后台启动 Flask + 打开 pywebview 窗口
双击桌面快捷方式即直接进入应用窗口，不弹浏览器、不弹命令行。
"""
import sys
import os
import time
import threading

# 让 vendor 里的依赖可用（包括 pywebview / bilibili_api）
def resource_path(rel=""):
    """打包(PyInstaller)时资源在 sys._MEIPASS，开发时在当前文件目录"""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel) if rel else base

BASE_DIR = resource_path()
VENDOR = os.path.join(BASE_DIR, "vendor")
if os.path.isdir(VENDOR) and VENDOR not in sys.path:
    sys.path.insert(0, VENDOR)

# ---- 1. 启动 Flask ----
def _start_flask():
    """后台线程启动 Flask，debug=False 避免重启两次"""
    os.chdir(BASE_DIR)
    from app import app, init_db
    init_db()
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)

# 起线程后台跑
flask_thread = threading.Thread(target=_start_flask, daemon=True)
flask_thread.start()

# 等 Flask 就绪
for _ in range(30):      # 最多等 3 秒
    time.sleep(0.1)
    try:
        import urllib.request
        urllib.request.urlopen("http://127.0.0.1:5000/pomodoro", timeout=1)
        break
    except Exception:
        continue
else:
    # 等超时也继续打开窗口，pywebview 会在网络失败时显示错误页
    pass

# ---- 2. 打开 WebView 窗口 ----
import webview

webview.create_window(
    title="注意力管理",
    url="http://127.0.0.1:5000/pomodoro",
    width=1100,
    height=720,
    min_size=(800, 520),
    text_select=True,
)
webview.start()

# ---- 3. 窗口关闭时清理 Flask ----
# Flask 跑在 daemon 线程里，主进程结束会自动回收；
# 额外保险：尝试结束 5000 端口进程
import subprocess, sys

# Windows 下隐藏 subprocess 黑窗
if sys.platform.startswith("win"):
    CREATE_NO_WINDOW = 0x08000000
    _flags = CREATE_NO_WINDOW
else:
    _flags = 0

try:
    result = subprocess.run(
        ["netstat", "-ano"], capture_output=True, text=True, creationflags=_flags
    )
    for line in result.stdout.splitlines():
        if ":5000" in line and "LISTENING" in line:
            pid = line.strip().split()[-1]
            subprocess.run(["taskkill", "/F", "/PID", pid],
                           capture_output=True, creationflags=_flags)
except Exception:
    pass
