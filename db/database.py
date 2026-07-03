"""
数据库模块 —— SQLite 持久化存储。
替换之前的 JSON 文件 + 内存 dict 方案。

表结构:
  users              — 用户
  npc_sessions       — 用户 × NPC 对话会话
  conversation_turns — 每轮对话记录
  key_memories       — NPC 记住的关键信息
"""

import os
import sqlite3
import threading
from contextlib import contextmanager
from typing import Any

import config


# 线程本地连接，避免 Flask 多线程冲突
_local = threading.local()


def get_db() -> sqlite3.Connection:
    """获取当前线程的数据库连接（自动创建）。"""
    if not hasattr(_local, "conn") or _local.conn is None:
        db_path = os.path.join(config.PROJECT_ROOT, "data", "app.db")
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        _local.conn = sqlite3.connect(db_path, check_same_thread=False)
        _local.conn.row_factory = sqlite3.Row
        _local.conn.execute("PRAGMA journal_mode=WAL")       # 并发写入
        _local.conn.execute("PRAGMA foreign_keys=ON")
    return _local.conn


@contextmanager
def transaction():
    """上下文管理器：自动 commit/rollback。"""
    db = get_db()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise


def init_db() -> None:
    """初始化数据库表（幂等，CREATE TABLE IF NOT EXISTS）。"""
    db = get_db()
    db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            username    TEXT    UNIQUE NOT NULL,
            password_hash TEXT   NOT NULL,
            created_at  TEXT    DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS npc_sessions (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id         INTEGER NOT NULL,
            npc_id          TEXT    NOT NULL,
            mood_value      INTEGER DEFAULT 60,
            created_at      TEXT    DEFAULT (datetime('now')),
            updated_at      TEXT    DEFAULT (datetime('now')),
            UNIQUE(user_id, npc_id)
        );

        CREATE TABLE IF NOT EXISTS conversation_turns (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id  INTEGER NOT NULL,
            speaker     TEXT    NOT NULL,   -- 'player' / 'npc'
            content     TEXT    NOT NULL,
            emotion     TEXT    DEFAULT '',
            turn_number INTEGER NOT NULL,
            created_at  TEXT    DEFAULT (datetime('now')),
            FOREIGN KEY (session_id) REFERENCES npc_sessions(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS key_memories (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id  INTEGER NOT NULL,
            topic       TEXT    NOT NULL,
            content     TEXT    NOT NULL,
            turn        INTEGER NOT NULL,
            created_at  TEXT    DEFAULT (datetime('now')),
            FOREIGN KEY (session_id) REFERENCES npc_sessions(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_turns_session
            ON conversation_turns(session_id, turn_number);
        CREATE INDEX IF NOT EXISTS idx_memories_session
            ON key_memories(session_id);
    """)
    db.commit()
    print("  [DB] 数据库表初始化完成")


# ═══════════════════════════════════════════════════════
# User CRUD
# ═══════════════════════════════════════════════════════

def create_user(username: str, password_hash: str) -> dict | None:
    """创建用户，返回 {id, username}；用户已存在返回 None。"""
    try:
        with transaction() as db:
            cur = db.execute(
                "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                (username, password_hash),
            )
            return {"id": cur.lastrowid, "username": username}
    except sqlite3.IntegrityError:
        return None


def get_user_by_username(username: str) -> dict | None:
    """按用户名查找用户。"""
    db = get_db()
    row = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    return dict(row) if row else None


def get_user_by_id(user_id: int) -> dict | None:
    """按 ID 查找用户。"""
    db = get_db()
    row = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


# ═══════════════════════════════════════════════════════
# Session CRUD
# ═══════════════════════════════════════════════════════

def get_or_create_session(user_id: int, npc_id: str,
                          npc_name: str, npc_role: str, npc_location: str,
                          initial_mood: int = 60) -> dict:
    """获取或创建用户对某个 NPC 的会话。返回 {id, mood_value, ...}。"""
    db = get_db()
    row = db.execute(
        "SELECT * FROM npc_sessions WHERE user_id = ? AND npc_id = ?",
        (user_id, npc_id),
    ).fetchone()
    if row:
        return dict(row)

    # 使用 memory/store.py 检查是否有旧 JSON 数据可以迁移
    # （暂时跳过迁移，直接创建新会话）
    with transaction() as txn:
        cur = txn.execute(
            """INSERT INTO npc_sessions (user_id, npc_id, mood_value)
               VALUES (?, ?, ?)""",
            (user_id, npc_id, initial_mood),
        )
        return {
            "id": cur.lastrowid,
            "user_id": user_id,
            "npc_id": npc_id,
            "mood_value": initial_mood,
        }


def update_session_mood(session_id: int, mood_value: int) -> None:
    """更新会话的心情值。"""
    db = get_db()
    db.execute(
        "UPDATE npc_sessions SET mood_value = ?, updated_at = datetime('now') WHERE id = ?",
        (mood_value, session_id),
    )
    db.commit()


def delete_session(user_id: int, npc_id: str) -> None:
    """删除会话（级联删除对话记录和记忆）。"""
    with transaction() as db:
        db.execute(
            "DELETE FROM npc_sessions WHERE user_id = ? AND npc_id = ?",
            (user_id, npc_id),
        )


# ═══════════════════════════════════════════════════════
# Conversation CRUD
# ═══════════════════════════════════════════════════════

def add_conversation_turn(session_id: int, speaker: str,
                          content: str, emotion: str = "",
                          turn_number: int | None = None) -> dict:
    """添加一条对话记录。返回 {id, ...}。"""
    db = get_db()
    if turn_number is None:
        # 自动计算 turn_number
        row = db.execute(
            "SELECT COALESCE(MAX(turn_number), 0) + 1 FROM conversation_turns WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        turn_number = row[0]
    cur = db.execute(
        """INSERT INTO conversation_turns (session_id, speaker, content, emotion, turn_number)
           VALUES (?, ?, ?, ?, ?)""",
        (session_id, speaker, content, emotion, turn_number),
    )
    db.commit()
    return {"id": cur.lastrowid, "session_id": session_id,
            "speaker": speaker, "turn_number": turn_number}


def get_recent_turns(session_id: int, limit: int = 10) -> list[dict]:
    """获取会话的最近 N 条对话。"""
    db = get_db()
    rows = db.execute(
        """SELECT speaker, content, emotion, turn_number
           FROM conversation_turns
           WHERE session_id = ?
           ORDER BY turn_number DESC
           LIMIT ?""",
        (session_id, limit),
    ).fetchall()
    # 返回按时间升序
    return [dict(r) for r in reversed(rows)]


def get_all_turns(session_id: int) -> list[dict]:
    """获取会话的所有对话记录。"""
    db = get_db()
    rows = db.execute(
        "SELECT speaker, content, emotion FROM conversation_turns WHERE session_id = ? ORDER BY turn_number",
        (session_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def count_turns(session_id: int) -> int:
    """统计会话的对话条数。"""
    db = get_db()
    row = db.execute(
        "SELECT COUNT(*) FROM conversation_turns WHERE session_id = ?",
        (session_id,),
    ).fetchone()
    return row[0]


# ═══════════════════════════════════════════════════════
# Key Memory CRUD
# ═══════════════════════════════════════════════════════

def add_key_memory(session_id: int, topic: str, content: str, turn: int) -> None:
    """添加一条关键记忆，超过 MAX_KEY_MEMORIES 则淘汰最旧的。"""
    with transaction() as db:
        db.execute(
            "INSERT INTO key_memories (session_id, topic, content, turn) VALUES (?, ?, ?, ?)",
            (session_id, topic, content, turn),
        )
        # 只保留最近 N 条
        db.execute(
            """DELETE FROM key_memories WHERE id IN (
               SELECT id FROM key_memories WHERE session_id = ?
               ORDER BY id ASC LIMIT MAX(0, (SELECT COUNT(*) - ? FROM key_memories WHERE session_id = ?))
            )""",
            (session_id, config.MAX_KEY_MEMORIES, session_id),
        )


def get_key_memories(session_id: int) -> list[dict]:
    """获取会话的所有关键记忆。"""
    db = get_db()
    rows = db.execute(
        "SELECT topic, content, turn FROM key_memories WHERE session_id = ? ORDER BY id",
        (session_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def reset_session_data(session_id: int) -> None:
    """清空会话的对话记录和记忆（保留会话本身）。"""
    with transaction() as db:
        db.execute("DELETE FROM conversation_turns WHERE session_id = ?", (session_id,))
        db.execute("DELETE FROM key_memories WHERE session_id = ?", (session_id,))
