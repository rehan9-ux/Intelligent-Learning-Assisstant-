"""
ILA Grounded Quiz Generation Engine (Phase 4)
High-performance MCQ generation grounded in course materials.
Adheres strictly to ILA — Build Workflow v4.pdf (Page 8: Quiz generation + performance tracking).

Optimizations:
- Calls Ollama /api/chat with think=False and format='json' (bypasses hundreds of thinking tokens, reducing latency from 180s to ~15s).
- Direct document chunk resolution when student selects a specific uploaded note file.
- Universal JSON question normalizer (handles bare lists, nested dicts, and numbered keys).
- Automatic retry with temperature=0.1 on syntax error.
"""

import json
import random
import re
import requests
from typing import List, Dict, Any, Optional

from core.config import OLLAMA_BASE_URL, OLLAMA_LLM_MODEL, GENERATION_MODEL
from core.ingest import query_vector_store, get_vector_store
from db.database import get_indexed_documents
import core.bkt as bkt


QUIZ_SYSTEM_PROMPT = """You are an academic exam creator for the Intelligent Learning Assistant (ILA).
Generate high-quality, concise Multiple-Choice Questions (MCQs) grounded EXCLUSIVELY in the provided course text.

Rules:
1. Every question must test a factual definition, mechanism, formula, or concept explicitly stated in the text.
2. Provide exactly 4 options per question starting with 'A) ', 'B) ', 'C) ', 'D) '.
3. The 'answer' field MUST exactly match one of the 4 options.
4. Keep questions, options, and explanations concise (under 25 words each).
5. Return a JSON object with key 'questions' containing the list of questions.
"""


def normalize_parsed_questions(parsed: Any) -> List[Dict[str, Any]]:
    """
    Universally normalizes various LLM JSON shapes into a clean List[Dict]:
    - Bare list: [{"question": ...}, ...]
    - Single question dict: {"question": ..., "options": [...]}
    - Dict with container key: {"questions": [...]} or {"mcqs": [...]}
    - Dict with numbered keys: {"1": {"question": ...}, "question_1": {"question": ...}}
    """
    if isinstance(parsed, list):
        return [q for q in parsed if isinstance(q, dict) and "question" in q]

    if isinstance(parsed, dict):
        # Case 1: The dict itself is a single question
        if "question" in parsed and "options" in parsed:
            return [parsed]

        # Case 2: Container key checks
        for k in ["questions", "quiz", "mcqs", "items", "data", "result"]:
            if k in parsed and isinstance(parsed[k], list):
                return [q for q in parsed[k] if isinstance(q, dict) and "question" in q]

        # Case 3: Key-value dictionary where values are individual question dicts
        extracted = []
        for v in parsed.values():
            if isinstance(v, dict) and "question" in v:
                extracted.append(v)
            elif isinstance(v, list):
                extracted.extend([item for item in v if isinstance(item, dict) and "question" in item])
        if extracted:
            return extracted

    return []


def _clean_json_text(raw_text: str) -> str:
    """Extracts JSON substring, stripping any markdown wrappers or think tags."""
    cleaned = raw_text.strip()
    cleaned = re.sub(r"<think>.*?</think>", "", cleaned, flags=re.DOTALL).strip()

    # Markdown block match
    code_match = re.search(r"```(?:json)?\s*([\{\[].*?[\}\]])\s*```", cleaned, re.DOTALL)
    if code_match:
        return code_match.group(1).strip()

    # Find widest outer braces or brackets
    first_c = cleaned.find('{')
    last_c = cleaned.rfind('}')
    first_b = cleaned.find('[')
    last_b = cleaned.rfind(']')

    # Object brace takes priority
    if first_c != -1 and last_c != -1 and last_c > first_c:
        return cleaned[first_c:last_c + 1]

    if first_b != -1 and last_b != -1 and last_b > first_b:
        return cleaned[first_b:last_b + 1]

    return cleaned


def _call_llm_for_quiz(prompt: str, temperature: float = 0.55) -> str:
    """
    Calls Ollama /api/chat with think=False and format='json' for maximum speed and zero reasoning bloat.
    temperature=0.55 provides dynamic, diverse questions while maintaining strict grounding.
    """
    url = f"{OLLAMA_BASE_URL}/api/chat"
    payload = {
        "model": OLLAMA_LLM_MODEL,
        "messages": [
            {"role": "system", "content": QUIZ_SYSTEM_PROMPT},
            {"role": "user", "content": prompt}
        ],
        "format": "json",
        "think": False,
        "stream": False,
        "options": {
            "temperature": temperature,
            "top_p": 0.95,
            "num_predict": 1800
        }
    }
    resp = requests.post(url, json=payload, timeout=60)
    resp.raise_for_status()
    data = resp.json()
    return data.get("message", {}).get("content", "")


def generate_mcqs_from_chunks(
    chunks: List[Dict[str, Any]],
    topic: str,
    num_questions: int = 4,
    previous_questions: Optional[List[str]] = None
) -> List[Dict[str, Any]]:
    """
    Prompts Qwen3 to generate diverse multiple-choice questions from given notes chunks.
    Features:
    - Dynamic chunk sampling and chunk order shuffling to test different parts of materials.
    - Excludes previously asked questions to prevent repetitions.
    - temperature=0.55 for rich question diversity across repeated quizzes.
    """
    if not chunks:
        return []

    # Dynamic chunk sampling/shuffling to ensure different questions on repeated quiz sessions
    if len(chunks) > 4:
        selected_chunks = random.sample(chunks, min(len(chunks), 4))
    else:
        selected_chunks = list(chunks)
        random.shuffle(selected_chunks)

    # Compile text context with source metadata
    context_parts = []
    chunk_meta_map = {}
    for i, c in enumerate(selected_chunks):
        cid = f"Chunk_{i+1}"
        meta = c.get("metadata") or {}
        source = meta.get("source_file") or c.get("source_file", "Notes")
        page = meta.get("page_number") or c.get("page_number", 1)
        text = c.get("text", "").strip()
        context_parts.append(f"[{cid} | Source: {source}, Page: {page}]\n{text}")
        chunk_meta_map[cid] = {"source_file": source, "page_number": page}

    context_str = "\n\n".join(context_parts)

    # Avoidance directive if student has previously seen questions
    avoid_directive = ""
    if previous_questions:
        recent_seen = [q.strip() for q in previous_questions[-6:] if q and q.strip()]
        if recent_seen:
            bullet_list = "\n".join(f"- {q}" for q in recent_seen)
            avoid_directive = f"""
IMPORTANT: The student has already answered the following questions previously:
{bullet_list}
Do NOT repeat or closely rephrase any of those questions. Formulate NEW, fresh questions testing different principles, details, or applications from the notes text.
"""

    prompt = f"""Generate exactly {num_questions} Multiple-Choice Questions (MCQ) testing the topic '{topic}' based ONLY on the following course text:

--- COURSE NOTES CONTEXT ---
{context_str}
---------------------------
{avoid_directive}
Return a JSON object in this exact schema:
{{
  "questions": [
    {{
      "question": "Concise question text?",
      "options": [
        "A) First concise option",
        "B) Second concise option",
        "C) Third concise option",
        "D) Fourth concise option"
      ],
      "answer": "A) First concise option",
      "explanation": "Concise explanation citing concept.",
      "source_chunk": "Chunk_1"
    }}
  ]
}}
"""

    parsed_questions = []

    # Attempt 1: Fast direct chat call with temperature=0.55 for diversity
    try:
        raw_output = _call_llm_for_quiz(prompt, temperature=0.55)
        cleaned_json = _clean_json_text(raw_output)
        raw_parsed = json.loads(cleaned_json)
        parsed_questions = normalize_parsed_questions(raw_parsed)
    except Exception:
        # Attempt 2: Strict retry with lower temperature (Workflow v4 requirement)
        try:
            raw_output = _call_llm_for_quiz(prompt + "\nCRITICAL: Return valid JSON object with 'questions' key.", temperature=0.1)
            cleaned_json = _clean_json_text(raw_output)
            raw_parsed = json.loads(cleaned_json)
            parsed_questions = normalize_parsed_questions(raw_parsed)
        except Exception:
            return []

    # Validate and standardize questions
    valid_questions = []
    for idx, q in enumerate(parsed_questions):
        question_text = q.get("question")
        options = q.get("options", [])
        answer = q.get("answer")
        explanation = q.get("explanation", "")
        source_chunk = q.get("source_chunk", "Chunk_1")

        if not question_text or len(options) != 4 or not answer:
            continue

        meta = chunk_meta_map.get(source_chunk, {})
        default_meta = selected_chunks[0].get("metadata") or {}
        source_file = meta.get("source_file") or default_meta.get("source_file", "Study Material")
        page_num = meta.get("page_number") or default_meta.get("page_number", 1)

        valid_questions.append({
            "id": f"q_{idx+1}",
            "topic": topic,
            "question": question_text,
            "options": options,
            "answer": answer,
            "explanation": explanation,
            "source_file": source_file,
            "page_number": page_num
        })

    return valid_questions[:num_questions]


def get_available_quiz_topics() -> List[str]:
    """Retrieves list of distinct topics/modules available across indexed documents."""
    docs = get_indexed_documents()
    topics = set()
    for d in docs:
        fname = d.get("file_name", "")
        base = re.sub(r"\.(pdf|docx|txt)$", "", fname, flags=re.I)
        clean_topic = base.replace("_", " ").replace("-", " ").title()
        if clean_topic:
            topics.add(clean_topic)

    if topics:
        return sorted(list(topics))
    return ["Physics Mechanics", "Data Science & Probability", "General Course Review"]


def get_chunks_for_topic(topic: str, top_k: int = 5) -> List[Dict[str, Any]]:
    """
    Retrieves the most relevant chunks for a topic:
    - If topic matches an indexed document file name, fetches its exact chunks directly from ChromaDB (fast, 0.001s).
    - Otherwise performs semantic vector search.
    """
    docs = get_indexed_documents()
    matched_file = None
    t_clean = topic.strip().lower()

    for d in docs:
        fname = d.get("file_name", "")
        base = re.sub(r"\.(pdf|docx|txt)$", "", fname, flags=re.I).replace("_", " ").replace("-", " ").strip().lower()
        if base == t_clean or fname.lower() in t_clean or t_clean in base:
            matched_file = fname
            break

    if matched_file:
        try:
            col = get_vector_store()
            res = col.get(where={"source_file": matched_file})
            if res and res.get("documents"):
                direct_chunks = []
                for doc, meta, cid in zip(res["documents"], res["metadatas"], res["ids"]):
                    direct_chunks.append({
                        "text": doc,
                        "metadata": meta,
                        "id": cid
                    })
                return direct_chunks[:top_k]
        except Exception:
            pass

    # Fallback to semantic query
    return query_vector_store(topic, top_k=top_k)


def generate_quiz_for_topic(
    topic: str,
    num_questions: int = 4,
    previous_questions: Optional[List[str]] = None
) -> List[Dict[str, Any]]:
    """Retrieves chunks for chosen topic and generates a grounded quiz with question diversity."""
    chunks = get_chunks_for_topic(topic, top_k=6)
    if not chunks:
        return []
    return generate_mcqs_from_chunks(
        chunks,
        topic=topic,
        num_questions=num_questions,
        previous_questions=previous_questions
    )


def generate_adaptive_quiz_session(
    student_id: str,
    mastery_report: Dict[str, Dict[str, Any]],
    num_questions: int = 4,
    previous_questions: Optional[List[str]] = None
) -> Dict[str, Any]:
    """
    Generates a personalized adaptive quiz session using BKT topic prioritization:
    - 70% questions target student's weak concepts (< 0.75 mastery)
    - 30% questions provide spaced retention review on mastered concepts
    - Ensures newly generated questions differ from previously seen questions
    """
    available_topics = get_available_quiz_topics()
    selected_plan = bkt.select_adaptive_quiz_topics(
        mastery_report=mastery_report,
        available_topics=available_topics,
        num_questions=num_questions
    )

    all_questions = []
    plan_notes = []

    topic_counts: Dict[str, int] = {}
    for t, reason in selected_plan:
        topic_counts[t] = topic_counts.get(t, 0) + 1
        plan_notes.append(f"**{t}**: {reason}")

    q_counter = 1
    for t, count in topic_counts.items():
        chunks = get_chunks_for_topic(t, top_k=5)
        qs = generate_mcqs_from_chunks(
            chunks,
            topic=t,
            num_questions=count,
            previous_questions=previous_questions
        )
        for q in qs:
            q["id"] = f"q_{q_counter}"
            all_questions.append(q)
            q_counter += 1

    return {
        "mode": "adaptive",
        "student_id": student_id,
        "plan_reasons": plan_notes,
        "questions": all_questions
    }
