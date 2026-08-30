"""
视频模块 — B站搜索 + 收藏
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
        # B 站返回的 total 是大致总数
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

    # 判断是否还有更多：本次返回数 < page_size 或者已没翻完 total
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


# ---------- 收藏 ----------

@video_bp.route("/api/video/favorites", methods=["GET"])
def list_favorites():
    """列出所有收藏（cover_url 自动转代理格式，兼容 ORB 跨域）"""
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM video_favorites ORDER BY favorited_at DESC"
    ).fetchall()
    conn.close()
    out = []
    for r in rows:
        item = dict(r)
        pic = item.get("cover_url", "") or ""
        # 旧数据存的可能是 //xxx.com 或 https://xxx.com，都转代理
        if pic.startswith("//"):
            pic = "https:" + pic
        if pic.startswith("http") and "/proxy/image" not in pic:
            pic = "/proxy/image?url=" + urllib.parse.quote(pic, safe="")
        item["cover_url"] = pic
        out.append(item)
    return jsonify(out)


@video_bp.route("/api/video/favorites", methods=["POST"])
def add_favorite():
    """收藏一个视频"""
    data = request.get_json()
    video_id = (data.get("video_id") or "").strip()
    if not video_id:
        return jsonify({"error": "video_id 必填"}), 400

    conn = get_db()
    try:
        conn.execute(
            """
            INSERT OR IGNORE INTO video_favorites
                (video_id, title, cover_url, duration, platform, url, favorited_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                video_id,
                data.get("title", ""),
                data.get("cover_url", ""),
                data.get("duration", ""),
                data.get("platform", "bilibili"),
                data.get("url", ""),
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
