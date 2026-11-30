"""
ILA Integration Boundary Adapter (Phase 3C-a)
Architectural decoupling layer: this is the ONLY module in ila_ui/ importing core/ and db/.
Streamlit UI views import only from this adapter, never touching RAG or DB internals directly.
"""

import hashlib
import requests
from typing import Dict, Any, List, Optional, Generator, Callable, Union
from pathlib import Path

# Core Configuration
from core.config import (
    OLLAMA_BASE_URL,
    OLLAMA_LLM_MODEL,
    OLLAMA_EMBED_MODEL,
    SQLITE_DB_PATH,
    CHROMA_DB_DIR
)

# SQLite Database imports (Ultra-fast, in-process)
from db.database import (
    init_db,
    is_document_indexed,
    get_indexed_documents,
    get_indexed_document_by_hash,
    get_notes_stats,
    create_conversation,
    find_empty_conversation,
    get_conversations,
    get_conversation,
    update_conversation_title,
    touch_conversation,
    delete_conversation,
    add_message,
    get_messages,
    get_or_create_profile,
    update_student_profile,
    reset_student_profile,
    record_quiz_result,
    get_quiz_history
)

# Initialize database schema on adapter load
init_db()


# --- Identity & Session ---

def get_student_id(name: str) -> str:
    """
    Derives a stable, isolated 12-char student ID from student name.
    Standardized per Phase 3C-a specification.
    """
    clean_name = name.strip().lower()
    if not clean_name:
        clean_name = "default_student"
    return hashlib.sha256(clean_name.encode("utf-8")).hexdigest()[:12]


# --- Notes Ingestion & Deduplication ---

def ingest_pdf_file(
    file_bytes: bytes,
    file_name: str,
    progress_callback: Optional[Callable[[int, int, str], None]] = None
) -> Dict[str, Any]:
    """
    Handles PDF ingestion with SHA-256 deduplication and progress updates.
    Returns status dict with chunk count or already-indexed notification.
    """
    try:
        from core.ingest import compute_file_hash, ingest_document
        file_hash = compute_file_hash(file_bytes)

        # Check deduplication cache
        if is_document_indexed(file_hash):
            existing = get_indexed_document_by_hash(file_hash)
            chunk_cnt = existing.get("chunk_count", 0) if existing else 0
            if progress_callback:
                progress_callback(100, 100, "Document already indexed.")
            return {
                "status": "already_indexed",
                "file_hash": file_hash,
                "file_name": file_name,
                "chunk_count": chunk_cnt,
                "message": f"'{file_name}' was already indexed previously ({chunk_cnt} chunks). Skipped re-embedding."
            }

        # Run ingestion
        res = ingest_document(
            pdf_input=file_bytes,
            filename=file_name,
            progress_callback=progress_callback
        )
        return {
            "status": "success",
            "file_hash": res.get("file_hash", file_hash),
            "file_name": file_name,
            "chunk_count": res.get("chunk_count", 0),
            "message": res.get("message", f"Successfully indexed {file_name}")
        }
    except Exception as e:
        return {
            "status": "error",
            "file_name": file_name,
            "error": str(e),
            "message": f"Failed to ingest '{file_name}': {str(e)}"
        }


def get_indexed_notes() -> List[Dict[str, Any]]:
    """Retrieves all indexed PDF notes and chunk counts."""
    return get_indexed_documents()


def get_available_documents() -> List[str]:
    """Retrieves sorted list of unique indexed PDF filenames for document filtering."""
    docs = get_indexed_documents()
    return sorted(list(set(d.get("file_name", "") for d in docs if d.get("file_name"))))


def get_notes_summary_stats() -> Dict[str, int]:
    """Instantaneous document and chunk counts from SQLite."""
    return get_notes_stats()


# --- Chat & Conversation Lifecycle ---

def get_student_conversations(student_id: str) -> List[Dict[str, Any]]:
    """Lists conversations owned by student."""
    return get_conversations(student_id)


def get_conversation_details(conv_id: str, student_id: str) -> Optional[Dict[str, Any]]:
    """Gets conversation with ownership verification."""
    return get_conversation(conv_id, student_id=student_id)


def create_or_reuse_chat(student_id: str, title: str = "New Conversation") -> str:
    """
    Creates a new conversation or reuses an existing empty one to prevent empty chat sprawl.
    Meets Gate A requirement.
    """
    return create_conversation(student_id, title=title)


def get_chat_messages(conv_id: str) -> List[Dict[str, Any]]:
    """Loads all messages for an active conversation in chronological order."""
    return get_messages(conv_id)


def save_user_message(conv_id: str, content: str) -> str:
    """Stores student message in database."""
    return add_message(conv_id=conv_id, role="user", content=content)


def save_assistant_message(
    conv_id: str,
    content: str,
    category: Optional[str] = None,
    topic: Optional[str] = None
) -> str:
    """
    Stores assistant response with Category and Topic tagging.
    Meets Gate A category & topic logging requirement.
    """
    return add_message(
        conv_id=conv_id,
        role="assistant",
        content=content,
        category=category,
        topic=topic or "general"
    )


def set_chat_title_from_question(conv_id: str, question: str) -> None:
    """Auto-titles chat from first student question (max 40 chars)."""
    clean_q = question.strip()
    title = clean_q[:37] + "..." if len(clean_q) > 40 else clean_q
    update_conversation_title(conv_id, title)


def remove_conversation(conv_id: str, student_id: str) -> bool:
    """Cascading deletion of conversation and its messages."""
    return delete_conversation(conv_id, student_id=student_id)


def rename_conversation(conv_id: str, new_title: str) -> None:
    """Renames an existing conversation (capped at 40 chars)."""
    update_conversation_title(conv_id, new_title)


# --- Question Answering & Routing Stream ---

def ask_question_stream(
    query: str,
    student_profile: Optional[Dict[str, Any]] = None,
    student_id: Optional[str] = None,
    source_filter: Optional[str] = None,
    conv_id: Optional[str] = None
) -> Generator[Dict[str, Any], None, None]:
    """
    Streams response from Phase 3B execution router.
    Automatically injects Phase 5 adaptive learning profile if student_id is provided.
    Optionally filters retrieval strictly by source PDF document.
    Enforces Phase 3C-b smart context (800-token budget) and follow-up query expansion when conv_id is provided.
    Yields events:
      - {"type": "metadata", "category": str, "classification": dict}
      - {"type": "token", "token": str}
      - {"type": "sources", "sources": list}
    """
    from core.context import select_balanced_context, expand_followup_query

    effective_query = query
    conv_history_str = None

    if conv_id:
        prior_messages = get_chat_messages(conv_id)
        if prior_messages:
            # Expand pronoun-heavy follow-up questions for accurate vector retrieval
            effective_query = expand_followup_query(query, prior_messages)
            # Select balanced prior dialogue respecting 800-token budget
            conv_history_str = select_balanced_context(prior_messages, query, max_tokens=800)

    if not student_profile and student_id:
        from core.adaptive import get_student_adaptive_profile
        student_profile = get_student_adaptive_profile(student_id)

    from core.executor import execute_stream
    return execute_stream(
        query=effective_query,
        student_profile=student_profile,
        source_filter=source_filter,
        conversation_history=conv_history_str
    )


# --- Quizzes & Bayesian Knowledge Tracing (Phase 4) ---

def get_quiz_topics() -> List[str]:
    """Retrieves list of distinct course modules available for quizzes."""
    from core.quiz import get_available_quiz_topics
    return get_available_quiz_topics()


def get_student_mastery(student_id: str) -> Dict[str, Dict[str, Any]]:
    """
    Computes per-topic Bayesian Knowledge Tracing mastery scores from student quiz history.
    """
    from core.bkt import compute_student_mastery_profiles
    history = get_quiz_history(student_id)
    return compute_student_mastery_profiles(history)


def generate_quiz(
    student_id: str,
    topic: Optional[str] = None,
    num_questions: int = 4,
    adaptive: bool = False
) -> Dict[str, Any]:
    """
    Generates a grounded quiz session (either specific topic or adaptive).
    Pulls historical questions to avoid repetition and ensure fresh questions every time.
    """
    from core.quiz import generate_quiz_for_topic, generate_adaptive_quiz_session

    # Retrieve recent questions attempted by this student to guarantee freshness
    history = get_quiz_history(student_id)
    seen_questions = [h.get("question") for h in history if h.get("question")]

    if adaptive:
        mastery_report = get_student_mastery(student_id)
        return generate_adaptive_quiz_session(
            student_id=student_id,
            mastery_report=mastery_report,
            num_questions=num_questions,
            previous_questions=seen_questions
        )
    else:
        chosen_topic = topic or "General Course Review"
        questions = generate_quiz_for_topic(
            chosen_topic,
            num_questions=num_questions,
            previous_questions=seen_questions
        )
        return {
            "mode": "topic",
            "topic": chosen_topic,
            "student_id": student_id,
            "questions": questions
        }


def submit_quiz_answers(
    student_id: str,
    results: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Records submitted student answers into SQLite and recomputes BKT mastery in batch.
    results items:
      - question: str
      - topic: str
      - options: list
      - selected_option: str
      - correct_answer: str
      - explanation: str
    """
    total = len(results)
    correct_count = 0

    for item in results:
        q_text = item.get("question", "")
        topic = item.get("topic", "General")
        opts = item.get("options", [])
        selected = item.get("selected_option", "")
        correct_ans = item.get("correct_answer", "")
        explanation = item.get("explanation", "")

        is_corr = (selected.strip() == correct_ans.strip())
        if is_corr:
            correct_count += 1

        record_quiz_result(
            student_id=student_id,
            topic=topic,
            question=q_text,
            options=opts,
            selected_option=selected,
            correct_answer=correct_ans,
            is_correct=is_corr,
            explanation=explanation
        )

    # Recompute mastery scores after each quiz session in batch (Workflow v4 requirement)
    updated_mastery = get_student_mastery(student_id)
    # Persist summary mastery into student profile
    simplified_mastery = {t: data["mastery_score"] for t, data in updated_mastery.items()}
    profile = get_or_create_profile(student_id)
    update_student_profile(
        student_id=student_id,
        level=profile.get("level", "beginner"),
        explanation_style=profile.get("explanation_style", "analogies"),
        mastery_dict=simplified_mastery
    )

    return {
        "total": total,
        "correct": correct_count,
        "score_percentage": round((correct_count / total) * 100, 1) if total > 0 else 0.0,
        "updated_mastery": updated_mastery
    }


def get_student_quiz_history(student_id: str) -> List[Dict[str, Any]]:
    """Retrieves chronological quiz attempts for student."""
    return get_quiz_history(student_id)


# --- Adaptive Explanations & Spaced Repetition (Phase 5) ---

def get_adaptive_profile(student_id: str) -> Dict[str, Any]:
    """
    Returns full student adaptive profile:
    - Level (beginner / intermediate / advanced)
    - Weak topics (< 0.75 threshold)
    - Confused topics (failed > 50% recently)
    - Explanation style
    """
    from core.adaptive import get_student_adaptive_profile
    return get_student_adaptive_profile(student_id)


def update_explanation_style(student_id: str, new_style: str) -> None:
    """Updates the student's preferred explanation pedagogy style."""
    from db.database import update_student_profile, get_or_create_profile
    prof = get_or_create_profile(student_id)
    update_student_profile(
        student_id=student_id,
        level=prof.get("level", "beginner"),
        explanation_style=new_style,
        mastery_dict=prof.get("mastery") or {}
    )


def get_revision_data(student_id: str) -> Dict[str, Any]:
    """
    Fetches comprehensive revision state for the Revision view:
    - Due today items (SuperMemo-2)
    - Confused topics needing remediation
    - All spaced repetition schedules
    """
    from core.adaptive import (
        get_due_spaced_reviews,
        get_all_spaced_schedules,
        get_confused_topics,
        sync_spaced_repetition_topics,
        get_student_adaptive_profile
    )
    # Sync topics from uploaded notes
    available_topics = get_quiz_topics()
    sync_spaced_repetition_topics(student_id, available_topics)

    due_reviews = get_due_spaced_reviews(student_id)
    all_schedules = get_all_spaced_schedules(student_id)
    confused_topics = get_confused_topics(student_id)
    profile = get_student_adaptive_profile(student_id)

    return {
        "due_reviews": due_reviews,
        "all_schedules": all_schedules,
        "confused_topics": confused_topics,
        "profile": profile
    }


def submit_spaced_review(student_id: str, topic: str, quality: int) -> Dict[str, Any]:
    """
    Records student recall rating (0-5) and updates SM-2 interval.
    """
    from core.adaptive import record_spaced_repetition_review
    return record_spaced_repetition_review(student_id, topic, quality)


def get_flashcards_for_topic(topic: str) -> List[Dict[str, Any]]:
    """
    Extracts high-yield concept review items from ChromaDB chunks for a topic.
    Filters out cover slides, slide deck footers, page counters, and instructor noise.
    Provides complete, clean, structured active recall cards.
    """
    import re
    from db.database import get_indexed_documents
    from core.ingest import get_vector_store

    docs = get_indexed_documents()
    matched_file = None
    t_clean = topic.strip().lower()

    for d in docs:
        fname = d.get("file_name", "")
        base = re.sub(r"\.(pdf|docx|txt)$", "", fname, flags=re.I).replace("_", " ").replace("-", " ").strip().lower()
        if base == t_clean or fname.lower() in t_clean or t_clean in base:
            matched_file = fname
            break

    if not matched_file:
        for d in docs:
            fname = d.get("file_name", "")
            if t_clean in fname.lower() or any(w in fname.lower() for w in t_clean.split() if len(w) > 3):
                matched_file = fname
                break

    if not matched_file:
        return []

    try:
        col = get_vector_store()
        res = col.get(where={"source_file": matched_file})
    except Exception:
        return []

    if not res or not res.get("documents"):
        return []

    raw_docs = res["documents"]
    raw_metas = res["metadatas"]

    # Boilerplate patterns to drop completely (footers, page numbers, prof info, dates)
    noise_patterns = [
        r'^\s*\d+\s*(?:/\s*\d+)?\s*$',  # 1, 50 / 56
        r'^\s*\d{1,2}/\d{1,2}/\d{2,4}\s*$', # 10/13/2025
        r'^\s*(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4}\s*$', # April 7, 2026
        r'.*(?:Dr\.|Prof\.|Instructor:).*',
        r'.*(?:The LNM Institute|University|College|Institute of Technology).*',
        r'^\s*SWE:\s*UNIT-\d+.*',
        r'^\s*Resources:\s*Chapter.*',
        r'^\s*(?:Unit|Chapter|Lecture|Session)\s*-\s*\d+.*'
    ]

    # Group by page to reassemble fragmented chunks and eliminate mid-sentence splits
    pages = {}
    for d, m in zip(raw_docs, raw_metas):
        p = m.get("page_number", 1)
        if p not in pages:
            pages[p] = []
        pages[p].append(d)

    deck_title_clean = re.sub(r'\.(pdf|docx|txt)$', '', matched_file, flags=re.I).lower().replace('_', ' ').replace('-', ' ')

    cards = []

    for p in sorted(pages.keys()):
        raw_text = "\n".join(pages[p])
        raw_lines = raw_text.split('\n')
        cleaned_lines = []
        for line in raw_lines:
            l = line.strip()
            if not l:
                continue
            if any(re.match(pat, l, re.IGNORECASE) for pat in noise_patterns):
                continue
            # Remove bullet symbols
            l = re.sub(r'^[o▪•\*\-]\s*', '', l).strip()
            l_lower = l.lower()
            if l_lower in [deck_title_clean, "transactional data", "outline", "software project management", "table of contents"]:
                continue
            if len(l) > 2:
                # Deduplicate adjacent duplicate lines caused by chunk overlap
                if not cleaned_lines or cleaned_lines[-1] != l:
                    cleaned_lines.append(l)

        if len(cleaned_lines) < 2:
            continue

        slide_text_lower = " ".join(cleaned_lines).lower()
        # Skip pure title / cover / table of contents slides
        if any(k in slide_text_lower[:90] for k in ["table of contents", "course syllabus", "outline"]):
            if len(cleaned_lines) < 4:
                continue

        # Skip slides that are just image captions
        if len(cleaned_lines) == 2 and cleaned_lines[1].lower().startswith("figure:"):
            continue

        # Find specific concept header
        header_idx = 0
        while header_idx < len(cleaned_lines) - 1:
            line = cleaned_lines[header_idx]
            if line.lower() in ["market basket analysis", "apriori algorithm", "rule generation", "frequent item generation"]:
                header_idx += 1
            else:
                break

        front = cleaned_lines[header_idx]
        back_lines = cleaned_lines[header_idx + 1:]

        # Clean front
        front = re.sub(r'^\d+[\.\)]\s*', '', front).strip().rstrip(':').strip()
        if len(front) < 3:
            continue

        # If front is generic (e.g. "Key Characteristics"), refine with sub-topic if available
        if front.lower() in ["key characteristics", "key terminologies", "steps", "introduction"]:
            sub_topic = None
            for bl in back_lines:
                clean_bl = re.sub(r'^\d+[\.\)]\s*', '', bl).strip()
                if clean_bl and len(clean_bl) < 35 and ':' in clean_bl:
                    sub_topic = clean_bl.split(':', 1)[0].strip()
                    break
                elif clean_bl and len(clean_bl) < 25 and not clean_bl.endswith('.'):
                    sub_topic = clean_bl
                    break
            if sub_topic:
                front = f"{front}: {sub_topic}"
            else:
                front = f"{topic} — {front}"

        # Format back lines into structured markdown bullets
        formatted_back_items = []
        for bl in back_lines:
            bl_clean = re.sub(r'^\d+[\.\)]\s*', '', bl).strip()
            if not bl_clean or bl_clean.lower() in ["market basket analysis", "apriori algorithm"]:
                continue
            # Format definitions (bolding term before colon)
            if ':' in bl_clean and not bl_clean.startswith('http'):
                parts = bl_clean.split(':', 1)
                if len(parts[0]) < 35:
                    bl_clean = f"**{parts[0].strip()}**: {parts[1].strip()}"
            formatted_back_items.append(f"• {bl_clean}")

        if not formatted_back_items:
            continue

        back = "\n\n".join(formatted_back_items[:6])

        # Filter out very short or empty cards
        if len(back.split()) < 10:
            continue

        cards.append({
            "id": f"card_{p}",
            "topic": topic,
            "front": front,
            "back": back,
            "source_file": matched_file,
            "page_number": p
        })

    return cards


# --- System Status & Health ---

def get_system_health(check_ollama: bool = True) -> Dict[str, Any]:
    """Checks backend status (Ollama, ChromaDB, SQLite) for Settings view."""
    ollama_ok = False
    if check_ollama:
        try:
            r = requests.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=1.0)
            ollama_ok = r.status_code == 200
        except Exception:
            ollama_ok = False

    # Fast instantaneous count from SQLite (sub-millisecond)
    stats = get_notes_stats()

    return {
        "ollama_online": ollama_ok,
        "ollama_url": OLLAMA_BASE_URL,
        "llm_model": OLLAMA_LLM_MODEL,
        "embed_model": OLLAMA_EMBED_MODEL,
        "sqlite_db_path": str(SQLITE_DB_PATH),
        "chroma_dir": str(CHROMA_DB_DIR),
        "total_documents": stats.get("total_documents", 0),
        "total_chunks": stats.get("total_chunks", 0)
    }


def get_student_profile(student_id: str) -> Dict[str, Any]:
    """Gets student profile dict."""
    return get_or_create_profile(student_id)


def clear_student_data(student_id: str) -> None:
    """Resets all profile data, quizzes, and conversations for student."""
    reset_student_profile(student_id)
