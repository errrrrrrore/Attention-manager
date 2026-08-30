"""
监测蓝图 — 进程自身 VS 系统整体 · 详细指标（psutil 后台线程缓存版）
"""
import os
import sys
import time
import threading
from collections import Counter

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "vendor"))

import psutil
from flask import Blueprint, render_template, jsonify, request

from db import get_db

monitor_bp = Blueprint("monitor", __name__, url_prefix="/monitor")

# 启动时间（由 app.py 注入，或模块加载时兜底）
START_TIME = time.time()

# ====================================================================
# psutil 后台采集线程（非阻塞 Flask 主线程）
# ====================================================================
# 所有 API 只读取这个 dict，完全不做耗时的 psutil 调用
# 采集中断 0.3 秒，频率 2 秒一次

_psutil_cache = {
    "ts": 0,
    "proc_cpu_percent": 0.0,
    "proc_cpu_user": 0.0,
    "proc_cpu_sys": 0.0,
    "proc_mem_rss_mb": 0.0,
    "proc_mem_vms_mb": 0.0,
    "proc_mem_percent": 0.0,
    "proc_threads": 0,
    "proc_children": 0,
    "proc_connections": 0,
    "proc_io_read_mb": 0.0,
    "proc_io_write_mb": 0.0,
    "proc_create_time": "",
    "sys_cpu_percent": 0.0,
    "sys_cpu_per_core": [],
    "sys_cpu_count_physical": 0,
    "sys_cpu_count_logical": 0,
    "sys_mem_total_gb": 0.0,
    "sys_mem_used_gb": 0.0,
    "sys_mem_available_gb": 0.0,
    "sys_mem_percent": 0.0,
    "sys_swap_total_gb": 0.0,
    "sys_swap_used_gb": 0.0,
    "sys_swap_percent": 0.0,
    "sys_disk_io_read_mb": 0.0,
    "sys_disk_io_write_mb": 0.0,
    "sys_net_sent_mb": 0.0,
    "sys_net_recv_mb": 0.0,
    "sys_boot_time": 0.0,
    "project_size_mb": 0.0,  # 项目文件夹总大小（60秒才刷新一次，较慢）
}
_psutil_lock = threading.Lock()
_proc = psutil.Process(os.getpid())


def _psutil_collector():
    """后台守护线程：每 2 秒采集一次（全程零阻塞 Flask 主线程）"""
    # --- cpu_percent 首次调用只初始化，不返回有效值 ---
    _proc.cpu_percent(interval=None)
    psutil.cpu_percent(interval=None, percpu=False)
    psutil.cpu_percent(interval=None, percpu=True)

    INTERVAL = 2.0
    project_dir = os.path.join(os.path.dirname(__file__), "..")
    def _walk_size(root):
        """递归计算文件夹总字节数（跳过无权限文件）"""
        total = 0
        for dirpath, _dirnames, filenames in os.walk(root, onerror=lambda e: None):
            for fn in filenames:
                try:
                    total += os.path.getsize(os.path.join(dirpath, fn))
                except OSError:
                    pass
        return total

    # 项目文件夹大小每 60 秒算一次（30 * 2s），首次循环就算
    project_size_countdown = 0
    while True:
        try:
            # ---- 全部用 interval=None，非阻塞！两次调用间的采样间隔由最后的 time.sleep 控制 ----
            proc_cpu = _proc.cpu_percent(interval=None)
            sys_cpu = psutil.cpu_percent(interval=None, percpu=False)
            per_core = psutil.cpu_percent(interval=None, percpu=True)

            # ---- 进程指标 ----
            try:
                pct = _proc.cpu_times()
                mem = _proc.memory_info()
                mem_pct = _proc.memory_percent()
                threads = _proc.num_threads()
                children = len(_proc.children(recursive=True))
                conns = len(_proc.net_connections(kind="inet"))
                io = _proc.io_counters() if hasattr(_proc, "io_counters") else None
                ct = _proc.create_time()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pct = None
                mem = None
                mem_pct = 0.0
                threads = children = conns = 0
                io = None
                ct = START_TIME

            # ---- 系统指标 ----
            smem = psutil.virtual_memory()
            swap = psutil.swap_memory()
            disk_io = psutil.disk_io_counters()
            net_io = psutil.net_io_counters()

            # ---- 项目文件夹大小（较慢，每 60 秒一次）----
            project_size_mb = None
            if project_size_countdown <= 0:
                try:
                    project_size_mb = round(_walk_size(project_dir) / 1024 / 1024, 1)
                except Exception:
                    pass
                project_size_countdown = 30  # 30 * 2s = 60s
            else:
                project_size_countdown -= 1

            with _psutil_lock:
                c = _psutil_cache
                c["ts"] = time.time()
                c["proc_cpu_percent"] = round(proc_cpu, 1)
                c["proc_cpu_user"] = round(pct.user, 1) if pct else 0
                c["proc_cpu_sys"] = round(pct.system, 1) if pct else 0
                c["proc_mem_rss_mb"] = round(mem.rss / 1024 / 1024, 1) if mem else 0
                c["proc_mem_vms_mb"] = round(mem.vms / 1024 / 1024, 1) if mem else 0
                c["proc_mem_percent"] = round(mem_pct, 2)
                c["proc_threads"] = threads
                c["proc_children"] = children
                c["proc_connections"] = conns
                c["proc_io_read_mb"] = round(io.read_bytes / 1024 / 1024, 1) if io else 0
                c["proc_io_write_mb"] = round(io.write_bytes / 1024 / 1024, 1) if io else 0
                c["proc_create_time"] = (
                    time.strftime("%H:%M:%S", time.localtime(ct)) if ct else "—"
                )
                c["sys_cpu_percent"] = round(sys_cpu, 1)
                c["sys_cpu_per_core"] = [round(v, 1) for v in per_core] if per_core else []
                c["sys_cpu_count_physical"] = psutil.cpu_count(logical=False) or 0
                c["sys_cpu_count_logical"] = psutil.cpu_count(logical=True) or 0
                c["sys_mem_total_gb"] = round(smem.total / 1024**3, 2)
                c["sys_mem_used_gb"] = round(smem.used / 1024**3, 2)
                c["sys_mem_available_gb"] = round(smem.available / 1024**3, 2)
                c["sys_mem_percent"] = smem.percent
                c["sys_swap_total_gb"] = round(swap.total / 1024**3, 2)
                c["sys_swap_used_gb"] = round(swap.used / 1024**3, 2)
                c["sys_swap_percent"] = swap.percent
                c["sys_disk_io_read_mb"] = round(disk_io.read_bytes / 1024**2, 1) if disk_io else 0
                c["sys_disk_io_write_mb"] = round(disk_io.write_bytes / 1024**2, 1) if disk_io else 0
                c["sys_net_sent_mb"] = round(net_io.bytes_sent / 1024**2, 1)
                c["sys_net_recv_mb"] = round(net_io.bytes_recv / 1024**2, 1)
                c["sys_boot_time"] = psutil.boot_time() or 0
                if project_size_mb is not None:
                    c["project_size_mb"] = project_size_mb

        except Exception as e:
            # 后台线程不能挂，异常吃掉等下一轮
            print(f"[psutil collector] warn: {e}")

        time.sleep(INTERVAL)


# ---- 启动后台线程（daemon=True 进程退出自动跟着走）----
_collector_thread = threading.Thread(target=_psutil_collector, daemon=True, name="psutil-collector")
_collector_thread.start()


# ====================================================================
# 页面 & API
# ====================================================================

@monitor_bp.route("/")
def dashboard():
    """监测仪表盘页面"""
    return render_template("monitor.html")


@monitor_bp.route("/api/stats")
def api_stats():
    """进程自身 / 系统整体 / 请求统计 三合一（全部读缓存 + SQLite 轻量查询）"""
    # ---- ① psutil 数据：直接读缓存（< 1ms）----
    with _psutil_lock:
        c = dict(_psutil_cache)

    # ---- ② 文件大小 ----
    base_dir = os.path.join(os.path.dirname(__file__), "..")
    def _fsize(p):
        try: return round(os.path.getsize(p) / 1024, 1)
        except OSError: return 0.0

    # ---- ③ 磁盘分区（不常变，直接算）----
    partitions = []
    for part in psutil.disk_partitions(all=False):
        try:
            u = psutil.disk_usage(part.mountpoint)
            partitions.append({
                "device": part.device or part.mountpoint,
                "mountpoint": part.mountpoint,
                "fstype": part.fstype,
                "total_gb": round(u.total / 1024**3, 1),
                "used_gb": round(u.used / 1024**3, 1),
                "free_gb": round(u.free / 1024**3, 1),
                "percent": u.percent,
            })
        except PermissionError:
            continue

    # ---- ④ 请求统计 ----
    conn = get_db()

    # 自动清理：行数超阈值才触发，避免每次 /api/stats 轮询都做 DELETE
    try:
        row_count = conn.execute("SELECT COUNT(*) AS c FROM request_logs").fetchone()["c"]
        if row_count > 1200:
            conn.execute(
                "DELETE FROM request_logs WHERE id NOT IN ("
                "  SELECT id FROM request_logs ORDER BY id DESC LIMIT 1000"
                ")"
            )
            conn.commit()
    except Exception:
        pass

    total_req = conn.execute("SELECT COUNT(*) AS c FROM request_logs").fetchone()["c"]
    today_req = conn.execute(
        "SELECT COUNT(*) AS c FROM request_logs WHERE DATE(created_at) = DATE('now', 'localtime')"
    ).fetchone()["c"]
    recent_req = conn.execute(
        "SELECT COUNT(*) AS c FROM request_logs WHERE created_at >= datetime('now', '-5 minutes', 'localtime')"
    ).fetchone()["c"]

    # 状态码分布
    status_rows = conn.execute(
        "SELECT status_code, COUNT(*) AS c FROM request_logs GROUP BY status_code"
    ).fetchall()
    status_dist = {}
    for r in status_rows:
        cls = f"{r['status_code'] // 100}xx"
        status_dist[cls] = status_dist.get(cls, 0) + r["c"]

    # Top 路径
    top_paths = conn.execute(
        "SELECT path, COUNT(*) AS c, AVG(duration_ms) AS avg_ms"
        " FROM request_logs GROUP BY path ORDER BY c DESC LIMIT 5"
    ).fetchall()

    # 响应时间 P95 / P99（SQLite 没有 PERCENTILE，用排序 + 近似位置）
    durations = [r["duration_ms"] for r in conn.execute(
        "SELECT duration_ms FROM request_logs WHERE duration_ms IS NOT NULL ORDER BY duration_ms ASC"
    ).fetchall()]
    n = len(durations)
    p95 = durations[max(0, int(n * 0.95) - 1)] if n else 0
    p99 = durations[max(0, int(n * 0.99) - 1)] if n else 0
    avg_dur = sum(durations) / n if n else 0

    # 每分钟请求趋势（最近 15 分钟）
    trend_rows = conn.execute(
        "SELECT strftime('%H:%M', created_at) AS m, COUNT(*) AS c"
        " FROM request_logs"
        " WHERE created_at >= datetime('now', '-15 minutes', 'localtime')"
        " GROUP BY m ORDER BY m ASC"
    ).fetchall()
    trend = [{"minute": r["m"], "count": r["c"]} for r in trend_rows]

    # 最慢单条
    slowest = conn.execute(
        "SELECT path, duration_ms FROM request_logs ORDER BY duration_ms DESC LIMIT 1"
    ).fetchone()

    conn.close()

    # ---- 组装返回 ----
    data = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "cache_age_sec": round(time.time() - c["ts"], 1),  # 调试用：看看缓存有多新

        "process": {
            "pid": os.getpid(),
            "uptime_seconds": int(time.time() - START_TIME),
            "create_time": c["proc_create_time"],
            "cpu_percent": c["proc_cpu_percent"],
            "cpu_user_sec": c["proc_cpu_user"],
            "cpu_sys_sec": c["proc_cpu_sys"],
            "memory_rss_mb": c["proc_mem_rss_mb"],
            "memory_vms_mb": c["proc_mem_vms_mb"],
            "memory_percent": c["proc_mem_percent"],
            "threads": c["proc_threads"],
            "children_count": c["proc_children"],
            "connections_count": c["proc_connections"],
            "io_read_mb": c["proc_io_read_mb"],
            "io_write_mb": c["proc_io_write_mb"],
            "db_size_kb": _fsize(os.path.join(base_dir, "data", "app.db")),
            "log_size_kb": _fsize(os.path.join(base_dir, "run.log")),
            "project_size_mb": c["project_size_mb"],
        },

        "system": {
            "uptime_seconds": int(time.time() - c["sys_boot_time"]) if c["sys_boot_time"] else 0,
            "cpu_percent": c["sys_cpu_percent"],
            "cpu_per_core": c["sys_cpu_per_core"],
            "cpu_count_logical": c["sys_cpu_count_logical"],
            "cpu_count_physical": c["sys_cpu_count_physical"],
            "memory_total_gb": c["sys_mem_total_gb"],
            "memory_used_gb": c["sys_mem_used_gb"],
            "memory_available_gb": c["sys_mem_available_gb"],
            "memory_percent": c["sys_mem_percent"],
            "swap_total_gb": c["sys_swap_total_gb"],
            "swap_used_gb": c["sys_swap_used_gb"],
            "swap_percent": c["sys_swap_percent"],
            "disk_io_read_mb": c["sys_disk_io_read_mb"],
            "disk_io_write_mb": c["sys_disk_io_write_mb"],
            "net_sent_mb": c["sys_net_sent_mb"],
            "net_recv_mb": c["sys_net_recv_mb"],
            "partitions": partitions,
        },

        "requests": {
            "total": total_req,
            "today": today_req,
            "last_5min": recent_req,
            "status_distribution": status_dist,
            "top_paths": [
                {"path": r["path"], "count": r["c"], "avg_ms": round(r["avg_ms"] or 0, 1)}
                for r in top_paths
            ],
            "p95_ms": round(p95, 1),
            "p99_ms": round(p99, 1),
            "avg_ms": round(avg_dur, 1),
            "trend_15min": trend,
            "slowest": {
                "path": slowest["path"],
                "ms": round(slowest["duration_ms"], 1),
            } if slowest else None,
        },
    }

    return jsonify(data)


# ====================================================================
# 请求日志
# ====================================================================

@monitor_bp.route("/api/requests")
def api_requests():
    """最近请求日志（默认 50 条，可 ?limit=N）"""
    limit = min(int(request.args.get("limit", 50) or 50), 200)
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM request_logs ORDER BY created_at DESC LIMIT ?",
        (limit,),
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@monitor_bp.route("/api/requests/clear", methods=["POST"])
def api_clear_requests():
    """清空请求日志"""
    conn = get_db()
    conn.execute("DELETE FROM request_logs")
    conn.commit()
    conn.close()
    return jsonify({"ok": True})
