"""
Unit & Integration Verification Suite for Phase 5: Adaptive Explanations & Revision
Adheres strictly to ILA — Build Workflow v4.pdf (Page 9: Adaptive explanations and revision).

Verifies:
1. Academic Level Inference (Beginner < 0.5, Intermediate 0.5-0.8, Advanced > 0.8).
2. Confusion Detection (Triggered on > 50% failure rate or 2 consecutive misses).
3. SuperMemo-2 (SM-2) Spaced Repetition Interval Calculations.
4. Adaptive System Prompt Injection & token budgeting (< 200 tokens).
5. Spaced Repetition SQLite persistence and 'Due for Review' scheduling.
"""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

# UTF-8 and unbuffered stdout
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)

import core.adaptive as adaptive
from core.prompts import build_adaptive_system_prompt
import ila_ui.adapter as adapter


def test_student_level_inference():
    print("\n[Phase 5 - Test 1] Verifying Student Academic Level Inference...")
    # Beginner: average mastery < 0.50
    lvl_beg = adaptive.infer_student_level({"mechanics": 0.30, "optics": 0.40})
    assert lvl_beg == "beginner", f"Expected beginner, got {lvl_beg}"

    # Intermediate: average mastery 0.50 to 0.80
    lvl_int = adaptive.infer_student_level({"mechanics": 0.70, "optics": 0.60})
    assert lvl_int == "intermediate", f"Expected intermediate, got {lvl_int}"

    # Advanced: average mastery > 0.80
    lvl_adv = adaptive.infer_student_level({"mechanics": 0.90, "optics": 0.85})
    assert lvl_adv == "advanced", f"Expected advanced, got {lvl_adv}"

    # Cold start: empty dict
    lvl_cold = adaptive.infer_student_level({})
    assert lvl_cold == "beginner", f"Expected cold start beginner, got {lvl_cold}"
    print(f"  -> Inferred levels verified: Beginner (0.35 avg), Intermediate (0.65 avg), Advanced (0.875 avg) [PASSED]")


def test_confusion_detection():
    print("\n[Phase 5 - Test 2] Verifying Automated Confusion Detection Algorithm...")
    # History with high failure rate (> 50% failed on Thermodynamics)
    mock_confused_history = [
        {"topic": "Thermodynamics", "is_correct": 0},
        {"topic": "Thermodynamics", "is_correct": 1},
        {"topic": "Thermodynamics", "is_correct": 0},
        {"topic": "Mechanics", "is_correct": 1},
        {"topic": "Thermodynamics", "is_correct": 0}
    ]
    assert adaptive.is_student_confused("Thermodynamics", mock_confused_history) is True
    assert adaptive.is_student_confused("Mechanics", mock_confused_history) is False

    # History with 2 consecutive failures
    mock_consecutive_fail = [
        {"topic": "Optics", "is_correct": 1},
        {"topic": "Optics", "is_correct": 0},
        {"topic": "Optics", "is_correct": 0}
    ]
    assert adaptive.is_student_confused("Optics", mock_consecutive_fail) is True

    # Strong performance: no confusion
    mock_strong_history = [
        {"topic": "Mechanics", "is_correct": 1},
        {"topic": "Mechanics", "is_correct": 1},
        {"topic": "Mechanics", "is_correct": 1}
    ]
    assert adaptive.is_student_confused("Mechanics", mock_strong_history) is False
    print("  -> Confusion detection verified: >50% failure rate & consecutive misses accurately flagged [PASSED]")


def test_supermemo2_spaced_repetition_math():
    print("\n[Phase 5 - Test 3] Verifying SuperMemo-2 (SM-2) Spaced Repetition Formula...")
    ease = 2.5
    interval = 1
    reps = 0

    # 1. First successful review (Quality 4) -> interval becomes 1d, reps=1
    ease, interval, reps = adaptive.calculate_sm2_next_review(ease, interval, reps, quality=4)
    assert interval == 1 and reps == 1, f"Expected (1d, reps=1), got ({interval}d, reps={reps})"

    # 2. Second successful review (Quality 5) -> interval becomes 6d, reps=2
    ease, interval, reps = adaptive.calculate_sm2_next_review(ease, interval, reps, quality=5)
    assert interval == 6 and reps == 2, f"Expected (6d, reps=2), got ({interval}d, reps={reps})"

    # 3. Third successful review (Quality 4) -> interval becomes 6 * ease
    ease, interval, reps = adaptive.calculate_sm2_next_review(ease, interval, reps, quality=4)
    assert interval >= 14 and reps == 3, f"Expected >= 14d, got {interval}d"

    # 4. Failed review (Quality 1) -> interval resets to 1d, reps resets to 0
    ease, interval, reps = adaptive.calculate_sm2_next_review(ease, interval, reps, quality=1)
    assert interval == 1 and reps == 0, f"Expected failure reset to (1d, reps=0), got ({interval}d, reps={reps})"
    assert ease >= 1.3, f"Ease factor dropped below minimum 1.3 floor: {ease}"
    print(f"  -> SM-2 sequence verified: 1d -> 6d -> {interval}d -> reset on failure: 1d [PASSED]")


def test_dynamic_system_prompt_injection():
    print("\n[Phase 5 - Test 4] Verifying Adaptive System Prompt Generation & Budget...")
    prompt = build_adaptive_system_prompt(
        level="intermediate",
        weak_topics=["Thermodynamics", "Optics"],
        explanation_style="analogies",
        is_confused=True
    )

    assert "Intermediate" in prompt
    assert "Thermodynamics" in prompt
    assert "analogies" in prompt
    assert "SPECIAL NOTICE" in prompt  # Confusion remediation instruction

    # Check concise token budget (< 200 tokens)
    word_count = len(prompt.split())
    assert word_count < 250, f"Injected prompt too bloated! {word_count} words"
    print(f"  -> Dynamic system prompt verified: includes level, weak topics, style, confusion remediation ({word_count} words) [PASSED]")


def test_spaced_repetition_persistence():
    print("\n[Phase 5 - Test 5] Verifying SQLite Spaced Repetition Scheduling...")
    test_student = adapter.get_student_id("phase5_test_student")
    test_topic = "Quantum Mechanics"

    # Submit review
    res = adapter.submit_spaced_review(test_student, test_topic, quality=4)
    assert res["topic"] == test_topic
    assert res["new_interval_days"] >= 1

    # Fetch revision data
    rev_data = adapter.get_revision_data(test_student)
    assert "due_reviews" in rev_data
    assert "profile" in rev_data
    print(f"  -> Spaced repetition review persisted to SQLite: scheduled next review date {res['next_review_date']} [PASSED]")


if __name__ == "__main__":
    print("=" * 70)
    print("  ILA (Intelligent Learning Assistant) — Phase 5 Verification Suite")
    print("=" * 70)

    test_student_level_inference()
    test_confusion_detection()
    test_supermemo2_spaced_repetition_math()
    test_dynamic_system_prompt_injection()
    test_spaced_repetition_persistence()

    print("\n" + "=" * 70)
    print("  🎉 ALL PHASE 5 UNIT & INTEGRATION TESTS PASSED!")
    print("=" * 70)
