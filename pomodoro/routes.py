"""
番茄钟模块 — 路由
"""
from flask import Blueprint, render_template, request, jsonify
from db import get_db, now_local

pomodoro_bp = Blueprint("pomodoro", __name__)


@pomodoro_bp.route("/pomodoro")
def page():
    """番茄钟页面"""
    return render_template("pomodoro.html")


# ---------- API ----------

@pomodoro_bp.route("/api/tasks", methods=["GET"])
def list_tasks():
    """获取所有任务（按状态分组）"""
    conn = get_db()
    active = conn.execute(
        "SELECT * FROM pomodoro_tasks WHERE status = 'active' ORDER BY created_at DESC"
    ).fetchall()
    completed = conn.execute(
        "SELECT * FROM pomodoro_tasks WHERE status = 'completed' ORDER BY created_at DESC"
    ).fetchall()
    conn.close()
    return jsonify({
        "active": [dict(r) for r in active],
        "completed": [dict(r) for r in completed],
    })


@pomodoro_bp.route("/api/tasks", methods=["POST"])
def add_task():
    """添加新任务"""
    data = request.get_json()
    title = (data.get("title") or "").strip()
    minutes = int(data.get("minutes", 25) or 25)
    if not title:
        return jsonify({"error": "任务标题不能为空"}), 400

    conn = get_db()
    cur = conn.execute(
        "INSERT INTO pomodoro_tasks (title, estimated_minutes, created_at) VALUES (?, ?, ?)",
        (title, minutes, now_local()),
    )
    conn.commit()
    new_id = cur.lastrowid
    conn.close()
    return jsonify({"id": new_id, "title": title, "estimated_minutes": minutes})


@pomodoro_bp.route("/api/tasks/<int:task_id>/complete", methods=["POST"])
def complete_task(task_id):
    """完成一次番茄（增加计数 + 标记已完成）"""
    conn = get_db()
    conn.execute(
        "UPDATE pomodoro_tasks SET pomodoro_count = pomodoro_count + 1, status = 'completed' WHERE id = ?",
        (task_id,),
    )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM pomodoro_tasks WHERE id = ?", (task_id,)
    ).fetchone()
    conn.close()
    if not row:
        return jsonify({"error": "任务不存在"}), 404
    return jsonify(dict(row))


@pomodoro_bp.route("/api/tasks/<int:task_id>", methods=["DELETE"])
def delete_task(task_id):
    """删除任务"""
    conn = get_db()
    conn.execute("DELETE FROM pomodoro_tasks WHERE id = ?", (task_id,))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})
