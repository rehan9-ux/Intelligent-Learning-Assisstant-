"""
ILA Unified Application Database (Phase 3C-a)
Single SQLite database (data/ila_app.db) storing:
- schema_version
- conversations & messages (with category & topic tagging)
- indexed_documents (SHA-256 deduplication cache)
- student_profiles & quiz_results (for Phases 4 & 5)
- spaced_repetition (for Phase 5)
"""

import sqlite3
import json
import uuid
from datetime import datetime
from typing import Dict, Any, List, Optional
from pathlib import Path

from core.config import SQLITE_DB_PATH, DATA_DIR

SCHEMA_VERSION = 2


def get_db_connection() -> sqlite3.Connection:
    """Creates and returns a SQLite database connection with Row factory and FKs enabled."""
    conn = sqlite3.connect(str(SQLITE_DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    """Initializes the unified SQLite database schema, indexes, and migrations."""
    SQLITE_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    
    with get_db_connection() as conn:
        cursor = conn.cursor()

        # 1. Schema version tracking
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS schema_version (
                version INTEGER PRIMARY KEY,
                applied_at TEXT NOT NULL
            )
        """)

        # 2. Conversations Table (Phase 3C-a)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                student_id TEXT NOT NULL,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_conversations_student 
            ON conversations(student_id, updated_at DESC)
        """)

        # 3. Messages Table (Phase 3C-a) with Category & Topic tagging
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                conv_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                category TEXT,
                topic TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (conv_id) REFERENCES conversations(id) ON DELETE CASCADE
            )
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_messages_conv 
            ON messages(conv_id, created_at ASC)
        """)

        # 4. Indexed Documents Table (SHA-256 dedup cache)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS indexed_documents (
                file_hash TEXT PRIMARY KEY,
                file_name TEXT NOT NULL,
                chunk_count INTEGER NOT NULL,
                indexed_at TEXT NOT NULL
            )
        """)

        # 5. Quiz Results Table (for Phase 4)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS quiz_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT NOT NULL,
                topic TEXT NOT NULL,
                question TEXT NOT NULL,
                options_json TEXT,
                selected_option TEXT,
                correct_answer TEXT,
                is_correct INTEGER NOT NULL,
                explanation TEXT,
                timestamp TEXT NOT NULL
            )
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_student_topic 
            ON quiz_results(student_id, topic)
        """)

        # 6. Student Profiles Table (for Phases 4 & 5)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS student_profiles (
                student_id TEXT PRIMARY KEY,
                level TEXT DEFAULT 'beginner',
                explanation_style TEXT DEFAULT 'analogies',
                mastery_json TEXT DEFAULT '{}',
                updated_at TEXT NOT NULL
            )
        """)

        # 7. Spaced Repetition (SM-2) Tracking (for Phase 5)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS spaced_repetition (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT NOT NULL,
                topic TEXT NOT NULL,
                ease_factor REAL DEFAULT 2.5,
                interval INTEGER DEFAULT 1,
                repetitions INTEGER DEFAULT 0,
                next_review_date TEXT,
                last_reviewed_at TEXT,
                UNIQUE(student_id, topic)
            )
        """)

        # Record schema version if not present
        cursor.execute("SELECT version FROM schema_version WHERE version = ?", (SCHEMA_VERSION,))
        if not cursor.fetchone():
            cursor.execute(
                "INSERT INTO schema_version (version, applied_at) VALUES (?, ?)",
                (SCHEMA_VERSION, datetime.now().isoformat())
            )

        conn.commit()

    # Migrate legacy data from ila_students.db if it exists and ila_app.db is missing indexed docs
    _migrate_legacy_data()


def _migrate_legacy_data() -> None:
    """Migrates documents/profiles from legacy ila_students.db if present."""
    legacy_db = DATA_DIR / "ila_students.db"
    if not legacy_db.exists():
        return

    try:
        legacy_conn = sqlite3.connect(str(legacy_db))
        legacy_conn.row_factory = sqlite3.Row
        cur = legacy_conn.cursor()
        
        # Check if indexed_documents exists in legacy
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='indexed_documents'")
        if cur.fetchone():
            cur.execute("SELECT file_hash, file_name, chunk_count, indexed_at FROM indexed_documents")
            docs = [dict(row) for row in cur.fetchall()]
            if docs:
                with get_db_connection() as conn:
                    conn.executemany("""
                        INSERT OR IGNORE INTO indexed_documents (file_hash, file_name, chunk_count, indexed_at)
                        VALUES (:file_hash, :file_name, :chunk_count, :indexed_at)
                    """, docs)
                    conn.commit()
        legacy_conn.close()
    except Exception as e:
        # Migration is best-effort
        pass


# --- Conversation Lifecycle Helpers (Phase 3C-a) ---

def find_empty_conversation(student_id: str) -> Optional[str]:
    """
    Finds an existing empty conversation for a student (0 messages).
    Used to reuse empty chats on 'New Chat' click to avoid duplicate clutter.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT c.id FROM conversations c
            LEFT JOIN messages m ON c.id = m.conv_id
            WHERE c.student_id = ?
            GROUP BY c.id
            HAVING COUNT(m.id) = 0
            ORDER BY c.created_at DESC
            LIMIT 1
        """, (student_id,))
        row = cursor.fetchone()
        return row["id"] if row else None


def create_conversation(student_id: str, title: str = "New Conversation") -> str:
    """
    Creates a new conversation or reuses an existing empty conversation for the student.
    Returns the conversation ID.
    """
    empty_id = find_empty_conversation(student_id)
    if empty_id:
        return empty_id

    conv_id = uuid.uuid4().hex[:12]
    now = datetime.now().isoformat()
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO conversations (id, student_id, title, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
        """, (conv_id, student_id, title, now, now))
        conn.commit()
    return conv_id


def get_conversations(student_id: str) -> List[Dict[str, Any]]:
    """Lists all conversations for a student, ordered by most recently updated."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT c.id, c.student_id, c.title, c.created_at, c.updated_at,
                   COUNT(m.id) as message_count
            FROM conversations c
            LEFT JOIN messages m ON c.id = m.conv_id
            WHERE c.student_id = ?
            GROUP BY c.id
            ORDER BY c.updated_at DESC
        """, (student_id,))
        return [dict(row) for row in cursor.fetchall()]


def get_conversation(conv_id: str, student_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Gets conversation details, enforcing student ownership if student_id is provided."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        if student_id:
            cursor.execute("SELECT * FROM conversations WHERE id = ? AND student_id = ?", (conv_id, student_id))
        else:
            cursor.execute("SELECT * FROM conversations WHERE id = ?", (conv_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def update_conversation_title(conv_id: str, title: str) -> None:
    """Updates the title of a conversation (e.g. from first student question)."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE conversations 
            SET title = ?, updated_at = ?
            WHERE id = ?
        """, (title[:40], datetime.now().isoformat(), conv_id))
        conn.commit()


def touch_conversation(conv_id: str) -> None:
    """Updates the updated_at timestamp of a conversation."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE conversations 
            SET updated_at = ?
            WHERE id = ?
        """, (datetime.now().isoformat(), conv_id))
        conn.commit()


def delete_conversation(conv_id: str, student_id: Optional[str] = None) -> bool:
    """Deletes a conversation and cascades to its messages."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        if student_id:
            cursor.execute("SELECT id FROM conversations WHERE id = ? AND student_id = ?", (conv_id, student_id))
            if not cursor.fetchone():
                return False
        # Explicitly delete messages as failsafe cascade
        cursor.execute("DELETE FROM messages WHERE conv_id = ?", (conv_id,))
        cursor.execute("DELETE FROM conversations WHERE id = ?", (conv_id,))
        conn.commit()
        return True


# --- Message Helpers (Phase 3C-a) ---

def add_message(
    conv_id: str,
    role: str,
    content: str,
    category: Optional[str] = None,
    topic: Optional[str] = None
) -> str:
    """
    Inserts a message associated with a conversation.
    Records routing category and topic metadata for Phase 5.
    """
    msg_id = uuid.uuid4().hex[:12]
    now = datetime.now().isoformat()
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO messages (id, conv_id, role, content, category, topic, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (msg_id, conv_id, role, content, category, topic or "general", now))
        
        # Touch parent conversation
        cursor.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conv_id))
        conn.commit()
    return msg_id


def get_messages(conv_id: str) -> List[Dict[str, Any]]:
    """Retrieves all messages for a conversation ordered chronologically."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, conv_id, role, content, category, topic, created_at
            FROM messages
            WHERE conv_id = ?
            ORDER BY created_at ASC
        """, (conv_id,))
        return [dict(row) for row in cursor.fetchall()]


# --- Document Tracking Helpers ---

def is_document_indexed(file_hash: str) -> bool:
    """Checks if a PDF with this content hash is already indexed in the vector store."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM indexed_documents WHERE file_hash = ?", (file_hash,))
        return cursor.fetchone() is not None


def record_indexed_document(file_hash: str, file_name: str, chunk_count: int) -> None:
    """Records an indexed document in SQLite."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO indexed_documents (file_hash, file_name, chunk_count, indexed_at)
            VALUES (?, ?, ?, ?)
        """, (file_hash, file_name, chunk_count, datetime.now().isoformat()))
        conn.commit()


def get_indexed_documents() -> List[Dict[str, Any]]:
    """Returns list of indexed documents ordered by most recent."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT file_hash, file_name, chunk_count, indexed_at FROM indexed_documents ORDER BY indexed_at DESC")
        return [dict(row) for row in cursor.fetchall()]


def get_notes_stats() -> Dict[str, int]:
    """Fast, instantaneous query returning total documents and chunk count from SQLite (sub-millisecond)."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*), COALESCE(SUM(chunk_count), 0) FROM indexed_documents")
        row = cursor.fetchone()
        return {
            "total_documents": row[0] if row else 0,
            "total_chunks": row[1] if row else 0
        }


def get_indexed_document_by_hash(file_hash: str) -> Optional[Dict[str, Any]]:
    """Retrieves single document info by file hash."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT file_hash, file_name, chunk_count, indexed_at FROM indexed_documents WHERE file_hash = ?", (file_hash,))
        row = cursor.fetchone()
        return dict(row) if row else None


# --- Student Profile Helpers ---

def get_or_create_profile(student_id: str) -> Dict[str, Any]:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM student_profiles WHERE student_id = ?", (student_id,))
        row = cursor.fetchone()
        if row:
            res = dict(row)
            res["mastery"] = json.loads(res.get("mastery_json") or "{}")
            return res

        default_profile = {
            "student_id": student_id,
            "level": "beginner",
            "explanation_style": "analogies",
            "mastery_json": "{}",
            "updated_at": datetime.now().isoformat()
        }
        cursor.execute("""
            INSERT INTO student_profiles (student_id, level, explanation_style, mastery_json, updated_at)
            VALUES (:student_id, :level, :explanation_style, :mastery_json, :updated_at)
        """, default_profile)
        conn.commit()
        default_profile["mastery"] = {}
        return default_profile


def update_student_profile(student_id: str, level: str, explanation_style: str, mastery_dict: Dict[str, float]) -> None:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE student_profiles 
            SET level = ?, explanation_style = ?, mastery_json = ?, updated_at = ?
            WHERE student_id = ?
        """, (level, explanation_style, json.dumps(mastery_dict), datetime.now().isoformat(), student_id))
        conn.commit()


def reset_student_profile(student_id: str) -> None:
    """Resets student profile data and conversation history."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM quiz_results WHERE student_id = ?", (student_id,))
        cursor.execute("DELETE FROM student_profiles WHERE student_id = ?", (student_id,))
        cursor.execute("DELETE FROM spaced_repetition WHERE student_id = ?", (student_id,))
        cursor.execute("DELETE FROM conversations WHERE student_id = ?", (student_id,))
        conn.commit()


# --- Quiz Results Helpers (Phase 4) ---

def record_quiz_result(
    student_id: str,
    topic: str,
    question: str,
    options: List[str],
    selected_option: str,
    correct_answer: str,
    is_correct: bool,
    explanation: str = ""
) -> None:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO quiz_results (
                student_id, topic, question, options_json, selected_option, 
                correct_answer, is_correct, explanation, timestamp
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            student_id, topic, question, json.dumps(options), selected_option,
            correct_answer, 1 if is_correct else 0, explanation, datetime.now().isoformat()
        ))
        conn.commit()


def get_quiz_history(student_id: str, topic: Optional[str] = None) -> List[Dict[str, Any]]:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        if topic:
            cursor.execute("""
                SELECT * FROM quiz_results 
                WHERE student_id = ? AND topic = ? 
                ORDER BY id ASC
            """, (student_id, topic))
        else:
            cursor.execute("""
                SELECT * FROM quiz_results 
                WHERE student_id = ? 
                ORDER BY id ASC
            """, (student_id,))
        return [dict(row) for row in cursor.fetchall()]
