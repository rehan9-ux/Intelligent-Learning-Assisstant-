"""
ILA Smarter Conversation Context Engine (Phase 3C-b)
Implements:
1. Balanced Context Window: Recent turns + older turns overlapping query keywords.
2. 800-Token Budget Guard: Ensures conversation history never crowds out retrieved notes.
3. Follow-up Query Expansion: Resolves short or pronoun-heavy follow-ups (e.g., 'what about the second one?')
   using prior turns so vector retrieval finds the exact relevant material.
"""

import re
from typing import List, Dict, Any, Optional

STOPWORDS = {
    "a", "an", "the", "in", "on", "at", "to", "for", "of", "with", "by", "from",
    "is", "are", "was", "were", "be", "been", "being", "have", "has", "had",
    "do", "does", "did", "can", "could", "will", "would", "shall", "should",
    "what", "which", "who", "whom", "whose", "where", "when", "why", "how",
    "tell", "explain", "describe", "elaborate", "give", "show", "please", "me", "about"
}

PRONOUNS_AND_FOLLOWUPS = [
    "it", "its", "this", "that", "these", "those",
    "the second", "the second one", "the third", "the other",
    "formula", "why so", "and why", "how come"
]


def extract_keywords(text: str) -> List[str]:
    """Extracts informative keywords (length >= 3, lowercase, no punctuation)."""
    words = re.findall(r'[a-zA-Z0-9_\-\']+', text.lower())
    return [w for w in words if len(w) >= 3 and w not in STOPWORDS]


def select_balanced_context(
    messages: List[Dict[str, Any]],
    current_query: str,
    max_tokens: int = 800
) -> str:
    """
    Selects balanced conversation context:
    - Recent turns (immediate dialogue continuity)
    - Older turns overlapping current query keywords
    - Capped at max_tokens (~4 chars/token = ~3200 chars)
    """
    if not messages or len(messages) < 2:
        return ""

    char_budget = max_tokens * 4
    query_keywords = set(extract_keywords(current_query))

    turn_pairs = []
    i = 0
    while i < len(messages):
        m = messages[i]
        if m.get("role") == "user":
            u_text = m.get("content", "").strip()
            a_text = ""
            if i + 1 < len(messages) and messages[i + 1].get("role") == "assistant":
                a_text = messages[i + 1].get("content", "").strip()
                i += 2
            else:
                i += 1
            turn_pairs.append((u_text, a_text))
        else:
            i += 1

    if not turn_pairs:
        return ""

    selected_pairs = []

    # 1. Always select the most recent turn pair
    recent_pair = turn_pairs[-1]
    selected_pairs.append(recent_pair)
    used_chars = len(recent_pair[0]) + len(recent_pair[1])

    # 2. Check older turn pairs for keyword overlap
    older_pairs = turn_pairs[:-1]
    scored_pairs = []
    for pair in older_pairs:
        pair_text = (pair[0] + " " + pair[1]).lower()
        score = sum(1 for kw in query_keywords if kw in pair_text)
        if score > 0:
            scored_pairs.append((score, pair))

    # Sort older pairs by keyword overlap score descending
    scored_pairs.sort(key=lambda x: x[0], reverse=True)

    for _, pair in scored_pairs:
        pair_chars = len(pair[0]) + len(pair[1])
        if used_chars + pair_chars <= char_budget:
            selected_pairs.insert(0, pair)
            used_chars += pair_chars
        else:
            break

    # Format dialogue cleanly
    formatted_lines = []
    for u, a in selected_pairs:
        if u:
            formatted_lines.append(f"Student: {u}")
        if a:
            a_clean = a[:400] + "..." if len(a) > 400 else a
            formatted_lines.append(f"ILA: {a_clean}")

    full_context = "\n".join(formatted_lines).strip()

    # Final hard limit check
    if len(full_context) > char_budget:
        full_context = full_context[-char_budget:]

    return full_context


def expand_followup_query(
    query: str,
    recent_messages: List[Dict[str, Any]]
) -> str:
    """
    Detects short or pronoun-heavy follow-up questions and enriches them
    with the subject/entity of previous turns so semantic retrieval succeeds.
    """
    clean_q = query.strip()
    words = clean_q.lower().split()

    if not recent_messages:
        return clean_q

    # Never expand standalone math expressions (e.g., "3+5", "sqrt(144)")
    from core.calculator import extract_direct_math_expression
    if extract_direct_math_expression(clean_q) is not None:
        return clean_q

    is_short = len(words) < 5
    has_pronoun = any(re.search(rf'\b{re.escape(p)}\b', clean_q.lower()) for p in PRONOUNS_AND_FOLLOWUPS)

    if not (is_short or has_pronoun):
        return clean_q

    # Find the most relevant prior subject
    context_subject = ""
    clean_q_lower = clean_q.lower()

    # Check for ordinal references (second, third, next)
    if any(k in clean_q_lower for k in ["second", "third", "next", "another"]):
        for m in reversed(recent_messages):
            txt = m.get("content", "")
            match = re.search(r"([A-Z][a-zA-Z0-9'\s]+(?:Law|Theorem|Rule|Method|Metric|Category))", txt)
            if match:
                base_subj = match.group(1).strip()
                if "second" in clean_q_lower and "First" in base_subj:
                    context_subject = base_subj.replace("First", "Second")
                else:
                    context_subject = base_subj
                break

    if not context_subject:
        for m in reversed(recent_messages):
            if m.get("topic") and m.get("topic") != "general":
                context_subject = m.get("topic")
                break
            if m.get("role") == "user":
                u_text = m.get("content", "").strip()
                u_clean = re.sub(r'^(what is|explain|define|tell me about|how does)\s+', '', u_text, flags=re.I).strip('?. ')
                if u_clean and len(u_clean) > 2:
                    context_subject = u_clean
                    break

    if not context_subject:
        return clean_q

    if len(context_subject) > 50:
        context_subject = context_subject[:47] + "..."

    return f"{clean_q} (Regarding: {context_subject})"
