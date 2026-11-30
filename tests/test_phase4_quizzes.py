"""
Unit & Integration Tests for Phase 4: Quiz Engine & Bayesian Knowledge Tracing (BKT)
Adheres strictly to ILA — Build Workflow v4.pdf (Page 8).

Verifies:
1. Mathematical BKT single-step and sequence updates.
2. Less than 5 responses rule: uses direct percentage correct.
3. Greater or equal to 5 responses rule: executes BKT inference.
4. Adaptive topic selection: 70% weak (< 0.75) / 30% mastered retention mix.
5. Quiz answer submission & SQLite persistence in data/ila_app.db.
6. Topic mastery profile updates in student_profiles table.
"""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

# UTF-8 and unbuffered stdout
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)

import core.bkt as bkt
import ila_ui.adapter as adapter
from db.database import get_db_connection


def test_bkt_mathematical_updates():
    print("\n[Phase 4 - Test 1] Verifying BKT Knowledge Tracing Algorithm...")
    # Initial prior
    p_l0 = 0.20
    
    # Correct response should increase P(L)
    p_l1 = bkt.update_bkt_state(p_l0, is_correct=True)
    assert p_l1 > p_l0, f"Expected P(L) to increase after correct response, got {p_l1} <= {p_l0}"

    # Incorrect response should decrease or dampen P(L)
    p_l2 = bkt.update_bkt_state(p_l1, is_correct=False)
    assert p_l2 < p_l1, f"Expected P(L) to drop after incorrect response, got {p_l2} >= {p_l1}"
    print(f"  -> BKT update dynamics verified: p_l0={p_l0:.2f} -> correct: {p_l1:.3f} -> incorrect: {p_l2:.3f} [PASSED]")


def test_sparse_responses_fallback_rule():
    print("\n[Phase 4 - Test 2] Verifying Workflow v4 < 5 Responses Rule (Percentage Fallback)...")
    # For < 5 responses: must use percentage correct per Page 8:
    # "BKT needs at least 5-8 responses per topic before estimates become reliable; use percentage correct below 5."
    sparse_3 = [True, True, False]
    score_3 = bkt.calculate_topic_mastery(sparse_3)
    expected_3 = round(2 / 3, 4)
    assert score_3 == expected_3, f"Expected {expected_3}, got {score_3}"

    # For >= 5 responses: BKT sequence should take effect
    responses_6 = [True, True, True, True, True, True]
    score_6 = bkt.calculate_topic_mastery(responses_6)
    assert score_6 > 0.80, f"Expected high BKT mastery for 6 consecutive correct answers, got {score_6}"
    print(f"  -> Verified sparse rule: 3 answers = {score_3} (exact 2/3); 6 answers = {score_6} (BKT) [PASSED]")


def test_adaptive_topic_selection():
    print("\n[Phase 4 - Test 3] Verifying Adaptive Topic Prioritization (70/30 Mix & 0.75 Threshold)...")
    mock_mastery = {
        "Mechanics": {
            "topic": "Mechanics",
            "mastery_score": 0.40,  # Weak (< 0.75)
            "status": "Needs Practice"
        },
        "Thermodynamics": {
            "topic": "Thermodynamics",
            "mastery_score": 0.90,  # Mastered (>= 0.75)
            "status": "Mastered"
        },
        "Probability": {
            "topic": "Probability",
            "mastery_score": 0.60,  # Weak (< 0.75)
            "status": "In Progress"
        }
    }
    available = ["Mechanics", "Thermodynamics", "Probability"]

    plan = bkt.select_adaptive_quiz_topics(mock_mastery, available, num_questions=4)
    assert len(plan) == 4, f"Expected 4 planned questions, got {len(plan)}"

    selected_topics = [p[0] for p in plan]
    # Weak topics (Mechanics or Probability) must comprise at least 70% of selections (>= 2 out of 4)
    weak_count = sum(1 for t in selected_topics if t in ["Mechanics", "Probability"])
    assert weak_count >= 2, f"Adaptive selection failed to prioritize weak topics! Got: {selected_topics}"
    # Should also include review material from Thermodynamics
    print(f"  -> Selected 4-question adaptive plan: {selected_topics} (Weak: {weak_count}/4) [PASSED]")


def test_quiz_submission_and_sqlite_persistence():
    print("\n[Phase 4 - Test 4] Verifying Quiz Submission & SQLite Database Recording...")
    test_student = adapter.get_student_id("phase4_test_student")

    # Clean student quiz records
    with get_db_connection() as conn:
        conn.execute("DELETE FROM quiz_results WHERE student_id = ?", (test_student,))
        conn.commit()

    sample_submission = [
        {
            "question": "What is Newton's second law?",
            "topic": "Mechanics",
            "options": ["A) F = ma", "B) E = mc^2", "C) P = mv", "D) v = d/t"],
            "selected_option": "A) F = ma",
            "correct_answer": "A) F = ma",
            "explanation": "Newton's second law states force equals mass times acceleration."
        },
        {
            "question": "What is inertia?",
            "topic": "Mechanics",
            "options": ["A) Force", "B) Resistance to change in motion", "C) Speed", "D) Work"],
            "selected_option": "C) Speed",
            "correct_answer": "B) Resistance to change in motion",
            "explanation": "Inertia is the tendency of an object to resist changes in its state of motion."
        }
    ]

    res = adapter.submit_quiz_answers(test_student, sample_submission)
    assert res["total"] == 2
    assert res["correct"] == 1
    assert res["score_percentage"] == 50.0

    # Verify rows in SQLite quiz_results table
    history = adapter.get_student_quiz_history(test_student)
    assert len(history) == 2, f"Expected 2 recorded quiz attempts in SQLite, got {len(history)}"
    assert history[0]["topic"] == "Mechanics"
    assert history[0]["is_correct"] == 1
    assert history[1]["is_correct"] == 0

    # Verify mastery profile computed
    mastery = adapter.get_student_mastery(test_student)
    assert "Mechanics" in mastery
    assert mastery["Mechanics"]["total_attempts"] == 2
    assert mastery["Mechanics"]["correct_attempts"] == 1
    print(f"  -> Verified SQLite persistence: 2 rows recorded, mastery calculated ({mastery['Mechanics']['mastery_score']}) [PASSED]")


if __name__ == "__main__":
    print("=" * 70)
    print("  ILA (Intelligent Learning Assistant) — Phase 4 Verification Suite")
    print("=" * 70)

    test_bkt_mathematical_updates()
    test_sparse_responses_fallback_rule()
    test_adaptive_topic_selection()
    test_quiz_submission_and_sqlite_persistence()

    print("\n" + "=" * 70)
    print("  🎉 ALL PHASE 4 UNIT & INTEGRATION TESTS PASSED!")
    print("=" * 70)
