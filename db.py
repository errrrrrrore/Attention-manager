"""
数据库工具模块 — 独立出来避免循环导入
时间策略：SQLite CURRENT_TIMESTAMP 默认写 UTC，统一改用 Python 显式存本地时间
"""
import sqlite3
import os
import datetime

DB_PATH = os.path.join(os.path.dirname(__file__), "data", "app.db")


def now_local():
    """返回当前本地时间字符串（yyyy-MM-dd HH:mm:ss），用于替代 SQLite CURRENT_TIMESTAMP"""
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_db():
    """获取数据库连接"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """初始化数据库表结构"""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = get_db()
    c = conn.cursor()

    # 注意：所有时间字段的 DEFAULT (datetime('now','localtime')) 是兜底安全网。
    # 正常 INSERT 流程统一使用 now_local() 显式写本地时间，避免 SQLite 默认 UTC 偏差。
    c.execute("""
        CREATE TABLE IF NOT EXISTS pomodoro_tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            estimated_minutes INTEGER NOT NULL DEFAULT 25,
            pomodoro_count INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'active',
            created_at TIMESTAMP DEFAULT (datetime('now', 'localtime'))
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS video_favorites (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            video_id TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL,
            cover_url TEXT,
            duration TEXT,
            platform TEXT NOT NULL DEFAULT 'bilibili',
            url TEXT,
            favorited_at TIMESTAMP DEFAULT (datetime('now', 'localtime'))
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS request_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            method TEXT NOT NULL,
            path TEXT NOT NULL,
            status_code INTEGER,
            duration_ms REAL,
            ip TEXT,
            created_at TIMESTAMP DEFAULT (datetime('now', 'localtime'))
        )
    """)

    c.execute("""
        CREATE INDEX IF NOT EXISTS idx_request_logs_created_at
        ON request_logs(created_at DESC)
    """)

    # 把历史 UTC 数据一次性修正为本地时间
    _migrate_utc_to_local(conn)

    conn.commit()
    conn.close()


def _migrate_utc_to_local(conn):
    """
    SQLite CURRENT_TIMESTAMP 默认写 UTC (Z 后缀)，东八区用户看到会差 8 小时。
    datetime(col, 'localtime') 会把 UTC 自动转本地时间；对已经是本地时间的不会变。
    """
    tables_cols = [
        ("pomodoro_tasks", "created_at"),
        ("video_favorites", "favorited_at"),
        ("request_logs", "created_at"),
    ]
    for tbl, col in tables_cols:
        try:
            conn.execute(
                f"UPDATE {tbl} SET {col} = datetime({col}, 'localtime') WHERE {col} IS NOT NULL"
            )
        except sqlite3.OperationalError:
            # 表可能还没创建
            pass
