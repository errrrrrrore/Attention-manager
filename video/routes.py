"""
视频模块 — B站搜索 + 收藏 + 收藏夹分类
"""
import sys
import os
import asyncio
import json
import urllib.parse

# 支持 pip install --target ./vendor 的本地安装
_vendor = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "vendor")
if os.path.isdir(_vendor) and _vendor not in sys.path:
    sys.path.insert(0, _vendor)

from flask import Blueprint, render_template, request, jsonify
from db import get_db, now_local

video_bp = Blueprint("video", __name__)


# ---------- 页面 ----------

@video_bp.route("/video")
def page():
    """视频搜索页面"""
    return render_template("video_search.html")


@video_bp.route("/video/favorites")
def favorites_page():
    """收藏列表页面"""
    return render_template("video_favorites.html")


# ---------- B站搜索 ----------

def search_bilibili(keyword: str, page: int = 1, page_size: int = 30):
    """
    使用 bilibili-api-python 搜索 B 站视频（支持翻页）。
    B 站接口 page_size 上限约 50，默认 30 比较稳。
    """
    try:
        from bilibili_api import search as bili_search

        async def _do_search():
            return await bili_search.search_by_type(
                keyword=keyword,
                search_type=bili_search.SearchObjectType.VIDEO,
                order_type=bili_search.OrderVideo.TOTALRANK,
                page=page,
                page_size=page_size,
            )

        results = asyncio.run(_do_search())
        items = results.get("result", []) or []
        total = results.get("numResults", results.get("total", 0)) or 0
        output = []
        for it in items:
            bvid = it.get("bvid", "")
            duration_str = it.get("duration", "")
            title = it.get("title", "")
            title = (title or "").replace("<em class=\"keyword\">", "").replace("</em>", "")
            pic = it.get("pic", "") or ""
            if pic.startswith("//"):
                pic = "https:" + pic
            if pic:
                pic = "/proxy/image?url=" + urllib.parse.quote(pic, safe="")
            output.append({
                "video_id": bvid,
                "title": title,
                "cover_url": pic,
                "duration": duration_str,
                "url": f"https://www.bilibili.com/video/{bvid}" if bvid else "",
                "platform": "bilibili",
            })
        return output, total
    except Exception as e:
        print(f"[bilibili-api-python 不可用，返回模拟数据] {e}")
        return [
            {
                "video_id": f"BV_demo_{i}",
                "title": f"【示例】{keyword} 相关视频 #{i+1}",
                "cover_url": "",
                "duration": f"{3+i%10}:{10+i%50:02d}",
                "url": "https://www.bilibili.com/",
                "platform": "bilibili",
            }
            for i in range(1, 6)
        ], 0


@video_bp.route("/api/video/search", methods=["GET"])
def api_search():
    """搜索接口 — 支持分页"""
    keyword = request.args.get("q", "").strip()
    if not keyword:
        return jsonify({"error": "关键词不能为空"}), 400
    page = int(request.args.get("page", 1) or 1)
    page_size = int(request.args.get("size", 30) or 30)

    results, total = search_bilibili(keyword, page=page, page_size=page_size)

    conn = get_db()
    fav_rows = conn.execute("SELECT video_id FROM video_favorites").fetchall()
    conn.close()
    fav_set = {r["video_id"] for r in fav_rows}

    for r in results:
        r["favorited"] = r["video_id"] in fav_set

    has_more = bool(results) and len(results) >= page_size and (
        (total and page * page_size < total) or not total
    )

    return jsonify({
        "keyword": keyword,
        "results": results,
        "page": page,
        "page_size": page_size,
        "total": total,
        "has_more": has_more,
    })


# ---------- 收藏夹 CRUD ----------

@video_bp.route("/api/video/folders", methods=["GET"])
def list_folders():
    """列出所有收藏夹 + 每个夹的视频数 + 未分类数量"""
    conn = get_db()

    # 所有自定义收藏夹
    folders = conn.execute(
        "SELECT id, name, created_at FROM video_folders ORDER BY name ASC"
    ).fetchall()

    # 各 folder 的视频数
    count_rows = conn.execute(
        """
        SELECT folder_id, COUNT(*) AS cnt
        FROM video_favorites
        GROUP BY folder_id
        """
    ).fetchall()
    counts = {r["folder_id"] or "null": r["cnt"] for r in count_rows}

    conn.close()

    # 给每个 folder 加上 count
    out_folders = []
    for f in folders:
        out_folders.append({
            "id": f["id"],
            "name": f["name"],
            "created_at": f["created_at"],
            "count": counts.get(f["id"], 0),
        })

    uncategorized_count = counts.get("null", 0)
    return jsonify({
        "folders": out_folders,
        "uncategorized_count": uncategorized_count,
    })


@video_bp.route("/api/video/folders", methods=["POST"])
def create_folder():
    """创建收藏夹"""
    data = request.get_json() or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "收藏夹名称不能为空"}), 400

    conn = get_db()
    try:
        # 防止重名
        exists = conn.execute(
            "SELECT id FROM video_folders WHERE name = ?", (name,)
        ).fetchone()
        if exists:
            return jsonify({"error": "收藏夹名称已存在"}), 409
        cur = conn.execute(
            "INSERT INTO video_folders (name, created_at) VALUES (?, ?)",
            (name, now_local()),
        )
        conn.commit()
        new_id = cur.lastrowid
    finally:
        conn.close()
    return jsonify({"ok": True, "id": new_id, "name": name})


@video_bp.route("/api/video/folders/<int:folder_id>", methods=["PUT"])
def rename_folder(folder_id):
    """重命名收藏夹"""
    data = request.get_json() or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "收藏夹名称不能为空"}), 400

    conn = get_db()
    try:
        # 目标名称是否被占用（排除自己）
        dup = conn.execute(
            "SELECT id FROM video_folders WHERE name = ? AND id != ?", (name, folder_id)
        ).fetchone()
        if dup:
            return jsonify({"error": "收藏夹名称已存在"}), 409

        cur = conn.execute(
            "UPDATE video_folders SET name = ? WHERE id = ?", (name, folder_id)
        )
        conn.commit()
        if cur.rowcount == 0:
            return jsonify({"error": "收藏夹不存在"}), 404
    finally:
        conn.close()
    return jsonify({"ok": True})


@video_bp.route("/api/video/folders/<int:folder_id>", methods=["DELETE"])
def delete_folder(folder_id):
    """删除收藏夹 — 里面的视频自动移到未分类(folder_id=NULL)"""
    conn = get_db()
    try:
        # 先把视频挪出来
        conn.execute(
            "UPDATE video_favorites SET folder_id = NULL WHERE folder_id = ?",
            (folder_id,)
        )
        cur = conn.execute("DELETE FROM video_folders WHERE id = ?", (folder_id,))
        conn.commit()
        if cur.rowcount == 0:
            return jsonify({"error": "收藏夹不存在"}), 404
    finally:
        conn.close()
    return jsonify({"ok": True})


# ---------- 收藏 ----------

def _proxy_pic(url):
    """统一封面图转代理格式"""
    pic = (url or "").strip()
    if not pic:
        return pic
    if pic.startswith("//"):
        pic = "https:" + pic
    if pic.startswith("http") and "/proxy/image" not in pic:
        pic = "/proxy/image?url=" + urllib.parse.quote(pic, safe="")
    return pic


@video_bp.route("/api/video/favorites", methods=["GET"])
def list_favorites():
    """
    列出收藏 — 支持 folder_id 筛选
    folder_id=null 字符串 → 只看未分类
    不传 folder_id → 返回全部
    """
    folder_raw = request.args.get("folder_id", None)
    conn = get_db()

    if folder_raw is None:
        rows = conn.execute(
            "SELECT * FROM video_favorites ORDER BY favorited_at DESC"
        ).fetchall()
    elif folder_raw == "null":
        rows = conn.execute(
            "SELECT * FROM video_favorites WHERE folder_id IS NULL ORDER BY favorited_at DESC"
        ).fetchall()
    else:
        try:
            fid = int(folder_raw)
        except ValueError:
            return jsonify({"error": "folder_id 必须是整数或 null"}), 400
        rows = conn.execute(
            "SELECT * FROM video_favorites WHERE folder_id = ? ORDER BY favorited_at DESC",
            (fid,)
        ).fetchall()

    conn.close()

    out = []
    for r in rows:
        item = dict(r)
        item["cover_url"] = _proxy_pic(item.get("cover_url", ""))
        out.append(item)
    return jsonify(out)


@video_bp.route("/api/video/favorites", methods=["POST"])
def add_favorite():
    """收藏一个视频 — 支持可选 folder_id"""
    data = request.get_json() or {}
    video_id = (data.get("video_id") or "").strip()
    if not video_id:
        return jsonify({"error": "video_id 必填"}), 400

    folder_id = data.get("folder_id")  # 可能是 None / 整数 / 0
    # 0 和 None 都表示未分类
    if folder_id in (None, 0, ""):
        folder_id = None
    else:
        try:
            folder_id = int(folder_id)
        except (TypeError, ValueError):
            folder_id = None

    conn = get_db()
    try:
        conn.execute(
            """
            INSERT OR IGNORE INTO video_favorites
                (video_id, title, cover_url, duration, platform, url, folder_id, favorited_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                video_id,
                data.get("title", ""),
                data.get("cover_url", ""),
                data.get("duration", ""),
                data.get("platform", "bilibili"),
                data.get("url", ""),
                folder_id,
                now_local(),
            ),
        )
        conn.commit()
    finally:
        conn.close()
    return jsonify({"ok": True, "video_id": video_id})


@video_bp.route("/api/video/favorites/<video_id>", methods=["DELETE"])
def remove_favorite(video_id):
    """取消收藏"""
    conn = get_db()
    conn.execute("DELETE FROM video_favorites WHERE video_id = ?", (video_id,))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@video_bp.route("/api/video/favorites/<video_id>/move", methods=["POST"])
def move_favorite(video_id):
    """把视频移到某个收藏夹（folder_id=null 表示未分类）"""
    data = request.get_json() or {}
    folder_id = data.get("folder_id")
    if folder_id in (None, 0, ""):
        folder_id = None
    else:
        try:
            folder_id = int(folder_id)
        except (TypeError, ValueError):
            return jsonify({"error": "folder_id 必须是整数"}), 400

    conn = get_db()
    try:
        cur = conn.execute(
            "UPDATE video_favorites SET folder_id = ? WHERE video_id = ?",
            (folder_id, video_id)
        )
        conn.commit()
        if cur.rowcount == 0:
            return jsonify({"error": "视频未收藏"}), 404
    finally:
        conn.close()
    return jsonify({"ok": True})


@video_bp.route("/api/video/favorites/check", methods=["POST"])
def check_favorites():
    """批量检查收藏状态"""
    data = request.get_json() or {}
    ids = data.get("video_ids", [])
    if not ids:
        return jsonify({})
    placeholders = ",".join("?" * len(ids))
    conn = get_db()
    rows = conn.execute(
        f"SELECT video_id FROM video_favorites WHERE video_id IN ({placeholders})",
        ids,
    ).fetchall()
    conn.close()
    return jsonify({r["video_id"]: True for r in rows})
