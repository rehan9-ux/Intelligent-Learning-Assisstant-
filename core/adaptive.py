"""
ILA Adaptive Learning & Spaced Repetition Engine (Phase 5)
Adheres strictly to ILA — Build Workflow v4.pdf (Page 9: Adaptive explanations and revision).

Core Capabilities:
1. Dynamic Student Profile Inference (level: beginner, intermediate, advanced; weak topics tracking).
2. Confusion Detection (identifies when student fails > 50% on a topic or 2 consecutive failures).
3. SuperMemo-2 (SM-2) Spaced Repetition Algorithm (schedules review intervals: 1d, 6d, I*EF).
4. Automated Concept Remediation (generates simplified explanations & flashcards for revision).
"""

from datetime import datetime, date, timedelta
from typing import Dict, Any, List, Optional, Tuple

from db.database import (
    get_db_connection,
    get_or_create_profile,
    update_student_profile,
    get_quiz_history
)
import core.bkt as bkt


# Research-backed thresholds from Workflow v4 Page 9
MASTERY_THRESHOLD = 0.75
LEVEL_BEGINNER_CEILING = 0.50
LEVEL_INTERMEDIATE_CEILING = 0.80

DEFAULT_EASE_FACTOR = 2.5
MIN_EASE_FACTOR = 1.3


def infer_student_level(mastery_dict: Dict[str, float]) -> str:
    """
    Infers academic level from per-topic BKT mastery scores:
    - Beginner: avg < 0.50
    - Intermediate: 0.50 <= avg <= 0.80
    - Advanced: avg > 0.80
    """
    if not mastery_dict:
        return "beginner"

    avg_score = sum(mastery_dict.values()) / len(mastery_dict)
    if avg_score < LEVEL_BEGINNER_CEILING:
        return "beginner"
    elif avg_score <= LEVEL_INTERMEDIATE_CEILING:
        return "intermediate"
    else:
        return "advanced"


def is_student_confused(topic: str, quiz_history: List[Dict[str, Any]]) -> bool:
    """
    Confusion Detection (Workflow v4 Page 9):
    Returns True if student fails > 50% of recent questions on a topic (min 2 attempts),
    or has 2 consecutive recent failures.
    """
    topic_clean = topic.strip().lower()
    topic_attempts = [
        r for r in quiz_history 
        if (r.get("topic") or "").strip().lower() == topic_clean
    ]

    if len(topic_attempts) < 2:
        return False

    recent = topic_attempts[-5:]
    correct_count = sum(1 for r in recent if bool(r.get("is_correct")))

    # Check 1: Accuracy below 50% on recent attempts
    if (correct_count / len(recent)) < 0.50:
        return True

    # Check 2: Last 2 attempts both incorrect
    if len(topic_attempts) >= 2 and not topic_attempts[-1].get("is_correct") and not topic_attempts[-2].get("is_correct"):
        return True

    return False


def get_confused_topics(student_id: str) -> List[str]:
    """Identifies all topics where the student currently exhibits active confusion."""
    history = get_quiz_history(student_id)
    all_topics = set((r.get("topic") or "General").strip() for r in history if r.get("topic"))
    confused = []
    for t in all_topics:
        if is_student_confused(t, history):
            confused.append(t)
    return sorted(confused)


def calculate_sm2_next_review(
    ease_factor: float,
    interval: int,
    repetitions: int,
    quality: int
) -> Tuple[float, int, int]:
    """
    SuperMemo-2 (SM-2) Spaced Repetition Algorithm (Workflow v4 Page 9):
    - quality: 0 to 5 (5=perfect, 4=correct after hesitation, 3=correct with difficulty, <3=fail)
    - Returns: (new_ease_factor, new_interval_days, new_repetitions)
    """
    quality = max(0, min(5, quality))
    ease = max(MIN_EASE_FACTOR, ease_factor)

    if quality >= 3:
        if repetitions == 0:
            new_interval = 1
        elif repetitions == 1:
            new_interval = 6
        else:
            new_interval = max(1, round(interval * ease))
        new_repetitions = repetitions + 1
        # Ease factor adjustment formula
        ease = ease + (0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02))
    else:
        new_repetitions = 0
        new_interval = 1

    new_ease = max(MIN_EASE_FACTOR, round(ease, 3))
    return new_ease, new_interval, new_repetitions


# --- Spaced Repetition Database Operations ---

def record_spaced_repetition_review(
    student_id: str,
    topic: str,
    quality: int
) -> Dict[str, Any]:
    """
    Updates the SM-2 spaced repetition schedule for a student and topic.
    Persists to SQLite (data/ila_app.db).
    """
    today_iso = date.today().isoformat()
    now_iso = datetime.now().isoformat()

    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT ease_factor, interval, repetitions FROM spaced_repetition
            WHERE student_id = ? AND topic = ?
        """, (student_id, topic))
        row = cursor.fetchone()

        if row:
            curr_ease, curr_interval, curr_reps = row["ease_factor"], row["interval"], row["repetitions"]
        else:
            curr_ease, curr_interval, curr_reps = DEFAULT_EASE_FACTOR, 1, 0

        new_ease, new_interval, new_reps = calculate_sm2_next_review(
            curr_ease, curr_interval, curr_reps, quality
        )

        next_date = (date.today() + timedelta(days=new_interval)).isoformat()

        cursor.execute("""
            INSERT INTO spaced_repetition (
                student_id, topic, ease_factor, interval, repetitions, next_review_date, last_reviewed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(student_id, topic) DO UPDATE SET
                ease_factor = excluded.ease_factor,
                interval = excluded.interval,
                repetitions = excluded.repetitions,
                next_review_date = excluded.next_review_date,
                last_reviewed_at = excluded.last_reviewed_at
        """, (student_id, topic, new_ease, new_interval, new_reps, next_date, now_iso))
        conn.commit()

        return {
            "topic": topic,
            "quality": quality,
            "new_interval_days": new_interval,
            "next_review_date": next_date,
            "new_ease_factor": new_ease,
            "repetitions": new_reps
        }


def get_due_spaced_reviews(student_id: str) -> List[Dict[str, Any]]:
    """
    Returns all topics that are due for revision today or overdue according to SM-2.
    """
    today_iso = date.today().isoformat()
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT topic, ease_factor, interval, repetitions, next_review_date, last_reviewed_at
            FROM spaced_repetition
            WHERE student_id = ? AND (next_review_date <= ? OR next_review_date IS NULL)
            ORDER BY next_review_date ASC
        """, (student_id, today_iso))
        return [dict(row) for row in cursor.fetchall()]


def get_all_spaced_schedules(student_id: str) -> List[Dict[str, Any]]:
    """Lists all topic schedules for student."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT topic, ease_factor, interval, repetitions, next_review_date, last_reviewed_at
            FROM spaced_repetition
            WHERE student_id = ?
            ORDER BY next_review_date ASC
        """, (student_id,))
        return [dict(row) for row in cursor.fetchall()]


def sync_spaced_repetition_topics(student_id: str, available_topics: List[str]) -> None:
    """Ensures all uploaded course topics exist in the spaced repetition schedule."""
    today_iso = date.today().isoformat()
    now_iso = datetime.now().isoformat()
    with get_db_connection() as conn:
        cursor = conn.cursor()
        for t in available_topics:
            cursor.execute("""
                INSERT OR IGNORE INTO spaced_repetition (
                    student_id, topic, ease_factor, interval, repetitions, next_review_date, last_reviewed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (student_id, t, DEFAULT_EASE_FACTOR, 1, 0, today_iso, now_iso))
        conn.commit()


# --- Full Student Adaptive Profile Aggregator ---

def get_student_adaptive_profile(student_id: str) -> Dict[str, Any]:
    """
    Aggregates a student's comprehensive profile for prompt injection and revision UI:
    - Inferred Level (Beginner / Intermediate / Advanced)
    - Weak Topics (< 0.75 threshold)
    - Confused Topics (Failed > 50% recently)
    - Due Spaced Repetition items
    - Preferred explanation style
    """
    raw_profile = get_or_create_profile(student_id)
    mastery_dict = raw_profile.get("mastery") or {}

    # Infer level
    level = infer_student_level(mastery_dict)

    # Detect weak topics
    weak_topics = [t for t, s in mastery_dict.items() if s < MASTERY_THRESHOLD]

    # Detect confusion
    confused_topics = get_confused_topics(student_id)

    # Update profile in SQLite if level changed
    if level != raw_profile.get("level"):
        update_student_profile(
            student_id=student_id,
            level=level,
            explanation_style=raw_profile.get("explanation_style", "analogies"),
            mastery_dict=mastery_dict
        )

    return {
        "student_id": student_id,
        "level": level,
        "explanation_style": raw_profile.get("explanation_style", "analogies"),
        "weak_topics": weak_topics,
        "confused_topics": confused_topics,
        "mastery": mastery_dict
    }
