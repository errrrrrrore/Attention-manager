"""
数据库工具模块 — 独立出来避免循环导入
时间策略：SQLite CURRENT_TIMESTAMP 默认写 UTC，统一改用 Python 显式存本地时间
"""
import sqlite3
import os
import sys
import datetime

def _app_data_dir():
    """打包后数据库写入 exe 同目录（可写持久化），开发时写入项目目录"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


DB_PATH = os.path.join(_app_data_dir(), "data", "app.db")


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
            folder_id INTEGER DEFAULT NULL,
            favorited_at TIMESTAMP DEFAULT (datetime('now', 'localtime'))
        )
    """)

    # 新增：收藏夹表（用户自定义分类）
    c.execute("""
        CREATE TABLE IF NOT EXISTS video_folders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT (datetime('now', 'localtime'))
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

    # 幂等 schema 迁移（老数据库升级）
    _migrate_add_folder_id(conn)

    conn.commit()
    conn.close()


def _migrate_utc_to_local(conn):
    """
    一次性迁移：把历史 UTC 时间戳转为本地时间。
    用 __migration_flags 表做幂等标记，避免每次重启都重复转换（会把已正确的本地时间再加8小时变成未来时间）。
    """
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS __migration_flags (
                flag TEXT PRIMARY KEY,
                applied_at TIMESTAMP DEFAULT (datetime('now', 'localtime'))
            )
        """)
        row = conn.execute(
            "SELECT flag FROM __migration_flags WHERE flag = 'utc_to_local_v1'"
        ).fetchone()
        if row:
            return  # 已经执行过了，跳过
    except sqlite3.OperationalError:
        pass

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
            pass

    try:
        conn.execute(
            "INSERT INTO __migration_flags (flag) VALUES ('utc_to_local_v1')"
        )
    except sqlite3.OperationalError:
        pass


def _migrate_add_folder_id(conn):
    """给 video_favorites 老数据库补 folder_id 列"""
    try:
        cols = [row[1] for row in conn.execute("PRAGMA table_info(video_favorites)").fetchall()]
        if "folder_id" not in cols:
            conn.execute("ALTER TABLE video_favorites ADD COLUMN folder_id INTEGER DEFAULT NULL")
    except sqlite3.OperationalError:
        pass
