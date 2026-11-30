"""
ILA Bayesian Knowledge Tracing (BKT) Engine (Phase 4)
Implements Bayesian Knowledge Tracing and Adaptive Topic Selection adhering to:
ILA — Build Workflow v4.pdf (Page 8: Quiz generation + performance tracking)

Key Architectural Rules:
- Fit / track a separate BKT state per topic (different topics have different learning curves).
- For topics with < 5 responses, use percentage correct (per Page 8 specification:
  'BKT needs at least 5–8 responses per topic before estimates become reliable; use percentage correct below 5').
- Threshold for mastery: 0.75 (75% mastery target).
- Adaptive mix: 70% weak topics (< 0.75) and 30% mastered material (>= 0.75) for retention review.
- Batch mastery recalculation after each quiz session.
"""

from typing import List, Dict, Any, Optional, Tuple
import math


# Default BKT standard parameters (Corbett & Anderson standard model for 4-option MCQs)
DEFAULT_P_L0 = 0.20   # Prior probability of knowing the concept before practice
DEFAULT_P_T = 0.15    # Transition probability (learning rate per practice opportunity)
DEFAULT_P_G = 0.25    # Guess probability (1/4 chance on 4-option multiple choice)
DEFAULT_P_S = 0.10    # Slip probability (making a careless mistake despite knowing concept)

MASTERY_THRESHOLD = 0.75  # Research-backed threshold from Workflow v4 Page 8
MIN_BKT_RESPONSES = 5     # Minimum observations required before full BKT updates


def update_bkt_state(
    p_l: float,
    is_correct: bool,
    p_t: float = DEFAULT_P_T,
    p_g: float = DEFAULT_P_G,
    p_s: float = DEFAULT_P_S
) -> float:
    """
    Updates the probability of knowledge P(L_t) to P(L_{t+1}) given a single student response.
    
    Formula:
    P(L_t | correct) = (P(L_t) * (1 - P(S))) / (P(L_t) * (1 - P(S)) + (1 - P(L_t)) * P(G))
    P(L_t | incorrect) = (P(L_t) * P(S)) / (P(L_t) * P(S) + (1 - P(L_t)) * (1 - P(G)))
    P(L_{t+1}) = P(L_t | obs) + (1 - P(L_t | obs)) * P(T)
    """
    p_l = max(0.01, min(0.99, p_l))

    if is_correct:
        numerator = p_l * (1.0 - p_s)
        denominator = numerator + (1.0 - p_l) * p_g
    else:
        numerator = p_l * p_s
        denominator = numerator + (1.0 - p_l) * (1.0 - p_g)

    if denominator <= 0:
        p_l_given_obs = p_l
    else:
        p_l_given_obs = numerator / denominator

    # Learning transition to next opportunity
    p_l_next = p_l_given_obs + (1.0 - p_l_given_obs) * p_t
    return max(0.0, min(1.0, p_l_next))


def calculate_topic_mastery(
    responses: List[bool],
    p_l0: float = DEFAULT_P_L0,
    p_t: float = DEFAULT_P_T,
    p_g: float = DEFAULT_P_G,
    p_s: float = DEFAULT_P_S
) -> float:
    """
    Calculates estimated mastery score [0.0, 1.0] from a sequence of student answers.
    Adheres strictly to Workflow v4:
    - If len(responses) < 5: returns accuracy percentage.
    - If len(responses) >= 5: executes full Bayesian Knowledge Tracing sequence.
    """
    if not responses:
        return 0.0

    n = len(responses)
    correct_count = sum(1 for r in responses if r)

    # Workflow v4 Page 8 requirement:
    # "BKT needs at least 5-8 responses per topic before estimates become reliable; use percentage correct below 5."
    if n < MIN_BKT_RESPONSES:
        return round(correct_count / n, 4)

    # Sequence update through BKT
    current_p_l = p_l0
    for is_correct in responses:
        current_p_l = update_bkt_state(current_p_l, is_correct, p_t=p_t, p_g=p_g, p_s=p_s)

    return round(current_p_l, 4)


def compute_student_mastery_profiles(
    quiz_results: List[Dict[str, Any]]
) -> Dict[str, Dict[str, Any]]:
    """
    Processes all historical quiz results for a student and computes:
    - per-topic mastery score (BKT or % correct)
    - total attempts
    - accuracy percentage
    - mastery status ('Mastered' >= 0.75, 'In Progress' 0.50-0.74, 'Needs Practice' < 0.50)
    """
    # Group results chronologically by topic
    topic_responses: Dict[str, List[bool]] = {}
    for r in quiz_results:
        topic = (r.get("topic") or "General").strip()
        is_corr = bool(r.get("is_correct"))
        if topic not in topic_responses:
            topic_responses[topic] = []
        topic_responses[topic].append(is_corr)

    mastery_report: Dict[str, Dict[str, Any]] = {}
    for topic, history in topic_responses.items():
        total = len(history)
        correct = sum(1 for h in history if h)
        accuracy = round(correct / total, 4) if total > 0 else 0.0
        mastery = calculate_topic_mastery(history)

        if mastery >= MASTERY_THRESHOLD:
            status = "Mastered"
            badge_color = "#def3e8"  # Green
            text_color = "#14532d"
        elif mastery >= 0.50:
            status = "In Progress"
            badge_color = "#faead6"  # Amber
            text_color = "#92400e"
        else:
            status = "Needs Practice"
            badge_color = "#fee2e2"  # Red
            text_color = "#991b1b"

        mastery_report[topic] = {
            "topic": topic,
            "mastery_score": mastery,
            "accuracy": accuracy,
            "total_attempts": total,
            "correct_attempts": correct,
            "status": status,
            "badge_color": badge_color,
            "text_color": text_color,
            "used_bkt": total >= MIN_BKT_RESPONSES
        }

    return mastery_report


def select_adaptive_quiz_topics(
    mastery_report: Dict[str, Dict[str, Any]],
    available_topics: List[str],
    num_questions: int = 4
) -> List[Tuple[str, str]]:
    """
    Implements Adaptive Topic Selection (Workflow v4 Page 8):
    - Identifies weak topics below 0.75 threshold.
    - Mixes 70% weak-topic questions with 30% mastered material for review retention.
    - Returns a list of (topic, reason_explanation) for the quiz engine.
    """
    if not available_topics:
        return [("General", "Course overview practice")] * num_questions

    # Partition available topics based on mastery report
    weak_topics: List[Tuple[str, float]] = []
    mastered_topics: List[Tuple[str, float]] = []
    untested_topics: List[str] = []

    for topic in available_topics:
        if topic in mastery_report:
            score = mastery_report[topic]["mastery_score"]
            if score < MASTERY_THRESHOLD:
                weak_topics.append((topic, score))
            else:
                mastered_topics.append((topic, score))
        else:
            untested_topics.append(topic)

    # Sort weak topics ascending (lowest score first = highest priority)
    weak_topics.sort(key=lambda x: x[1])
    # Sort mastered topics ascending (least practiced first)
    mastered_topics.sort(key=lambda x: x[1])

    # Target: 70% weak/untested, 30% review
    num_weak = max(1, math.ceil(num_questions * 0.70))
    num_review = num_questions - num_weak

    selected: List[Tuple[str, str]] = []

    # 1. Fill weak-topic quota
    candidates_priority = [t[0] for t in weak_topics] + untested_topics
    if not candidates_priority:
        candidates_priority = available_topics

    idx = 0
    while len(selected) < num_weak:
        t = candidates_priority[idx % len(candidates_priority)]
        if t in [w[0] for w in weak_topics]:
            m = next(w[1] for w in weak_topics if w[0] == t)
            reason = f"Targeting weaker topic ({int(m * 100)}% mastery) to strengthen understanding"
        else:
            reason = "Diagnostic practice on new/untested material"
        selected.append((t, reason))
        idx += 1

    # 2. Fill review/mastered quota
    review_pool = [t[0] for t in mastered_topics] if mastered_topics else available_topics
    r_idx = 0
    while len(selected) < num_questions:
        t = review_pool[r_idx % len(review_pool)]
        if t in [m[0] for m in mastered_topics]:
            reason = "Spaced review of previously mastered material"
        else:
            reason = "General course revision"
        selected.append((t, reason))
        r_idx += 1

    return selected[:num_questions]
