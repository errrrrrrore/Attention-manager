"""
个人注意力管理软件 — Flask 入口
"""
import os
import sys
import time
import urllib.request
import urllib.parse

# vendor 路径兜底（确保独立运行时三方依赖可导入）
VENDOR = os.path.join(os.path.dirname(__file__), "vendor")
if os.path.isdir(VENDOR):
    sys.path.insert(0, VENDOR)

from flask import Flask, redirect, url_for, Response, request, g

from db import init_db, get_db, now_local


def resource_path(rel=""):
    """打包(PyInstaller)时资源在 sys._MEIPASS，开发时在当前文件目录"""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel) if rel else base


app = Flask(
    __name__,
    template_folder=resource_path("templates"),
    static_folder=resource_path("static"),
)

# ---- 启动时间 ----
START_TIME = time.time()

# 注册各模块路由
from pomodoro.routes import pomodoro_bp
from video.routes import video_bp
from monitor.routes import monitor_bp

app.register_blueprint(pomodoro_bp)
app.register_blueprint(video_bp)
app.register_blueprint(monitor_bp)

# 把启动时间同步给 monitor 蓝图
import monitor.routes as _mr
_mr.START_TIME = START_TIME


# ---- 请求日志中间件 ----
# 记录每个请求：method / path / status / 耗时 / IP
@app.before_request
def _before_request():
    g._t0 = time.time()


@app.after_request
def _after_request(resp):
    t0 = getattr(g, "_t0", None)
    if t0 is None:
        return resp

    # 跳过静态文件、monitor 自己的 stats 轮询（避免无限膨胀）
    path = request.path or "/"
    if path.startswith("/static") or path.startswith("/proxy/image"):
        return resp
    if path == "/monitor/api/stats":
        return resp

    duration_ms = (time.time() - t0) * 1000
    try:
        conn = get_db()
        conn.execute(
            "INSERT INTO request_logs (method, path, status_code, duration_ms, ip, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                request.method,
                path,
                resp.status_code,
                duration_ms,
                request.remote_addr or "-",
                now_local(),
            ),
        )
        conn.commit()
        conn.close()
    except Exception:
        # 日志写失败绝对不能影响业务响应
        pass
    return resp


@app.route("/")
def index():
    """首页重定向到番茄钟"""
    return redirect(url_for("pomodoro.page"))


# ---- 图片代理：绕过 B 站 CDN 的 ORB 跨域拦截 ----
ALLOWED_HOSTS = ("hdslb.com", "bilibili.com")


@app.route("/proxy/image")
def proxy_image():
    url = urllib.parse.unquote_plus(request.args.get("url", ""))
    if not url or not url.startswith("http"):
        return Response("bad url", status=400)
    host = urllib.parse.urlparse(url).hostname or ""
    if not any(h in host for h in ALLOWED_HOSTS):
        return Response("host not allowed", status=403)

    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 AttentionManager/1.0",
        "Referer": "https://www.bilibili.com/",
    })
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = resp.read()
            ct = resp.headers.get("Content-Type", "image/jpeg")
            return Response(data, mimetype=ct)
    except Exception as e:
        return Response(f"fetch failed: {e}", status=502)


if __name__ == "__main__":
    init_db()
    app.run(debug=True, port=5000)
