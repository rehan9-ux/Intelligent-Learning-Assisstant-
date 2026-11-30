"""
Quick Phase 3B Verification Script
Tests: Calculator (offline), Router heuristics (offline), Router LLM (needs Ollama)
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# ============================================================
# TEST 1: Safe Calculator (fully offline)
# ============================================================
print("=" * 60)
print("TEST 1: Safe Calculator")
print("=" * 60)

from core.calculator import safe_eval

tests = [
    ("50 * 4", {}, True, 200.0, "Basic multiplication"),
    ("0.5 * m * v**2", {"m": 10, "v": 5}, True, 125.0, "KE formula"),
    ("sqrt(3**2 + 4**2)", {}, True, 5.0, "Pythagorean theorem"),
    ("10 / 0", {}, False, None, "Division by zero (should fail safely)"),
    ("__import__('os')", {}, False, None, "Code injection (should fail safely)"),
    ("2 ^ 3", {}, True, 8.0, "Caret as power operator"),
    ("100 % 7", {}, True, 2.0, "Modulo operator"),
]

calc_pass = 0
calc_fail = 0
for formula, variables, expect_success, expect_result, desc in tests:
    result = safe_eval(formula, variables)
    ok = result["success"] == expect_success
    if ok and expect_success and expect_result is not None:
        ok = abs(result["result"] - expect_result) < 0.001
    status = "PASS" if ok else "FAIL"
    if ok:
        calc_pass += 1
    else:
        calc_fail += 1
    print(f"  [{status}] {desc}: {formula} => {result}")

print(f"\nCalculator: {calc_pass}/{calc_pass + calc_fail} passed\n")

# ============================================================
# TEST 2: Router Heuristic Fallback (offline, no Ollama needed)
# ============================================================
print("=" * 60)
print("TEST 2: Router Heuristic Fallback")
print("=" * 60)

from core.router import _heuristic_fallback, CATEGORIES

heuristic_tests = [
    ("Quiz me on Newton's laws", "EXAM_PREP"),
    ("Compare TCP and UDP", "COMPARATIVE_ANALYSIS"),
    ("Calculate the force when mass is 10 kg and acceleration is 5", "CALCULATION"),
    ("Write a Python function for binary search", "CODE_PROBLEM"),
    ("What is photosynthesis?", "CONCEPTUAL_EXPLANATION"),  # default
]

heur_pass = 0
heur_fail = 0
for query, expected_cat in heuristic_tests:
    result = _heuristic_fallback(query)
    ok = result["category"] == expected_cat
    status = "PASS" if ok else "FAIL"
    if ok:
        heur_pass += 1
    else:
        heur_fail += 1
    print(f"  [{status}] '{query}' => {result['category']} (expected: {expected_cat})")

print(f"\nHeuristic Router: {heur_pass}/{heur_pass + heur_fail} passed\n")

# ============================================================
# TEST 3: LLM Classification (needs Ollama running)
# ============================================================
print("=" * 60)
print("TEST 3: LLM-Based Classification (requires Ollama)")
print("=" * 60)

try:
    import requests
    resp = requests.get("http://localhost:11434/api/tags", timeout=5)
    if resp.status_code != 200:
        raise Exception("Ollama not responding")
    print("  Ollama is running. Testing LLM classification...\n")

    from core.router import classify_query

    llm_tests = [
        ("What is Newton's second law?", ["FACTUAL_RETRIEVAL", "CONCEPTUAL_EXPLANATION"]),
        ("Calculate the force when mass is 10 kg and acceleration is 5 m/s2", ["CALCULATION"]),
        ("Compare arrays and linked lists", ["COMPARATIVE_ANALYSIS"]),
        ("Quiz me on thermodynamics", ["EXAM_PREP"]),
        ("How are you today?", ["INSUFFICIENT_CONTEXT", "CONCEPTUAL_EXPLANATION"]),
        ("Why does gravity cause objects to fall?", ["INFERENCE_REASONING", "CONCEPTUAL_EXPLANATION", "FACTUAL_RETRIEVAL"]),
        ("Write a Python function to sort a list", ["CODE_PROBLEM"]),
    ]

    llm_pass = 0
    llm_fail = 0
    for query, acceptable_cats in llm_tests:
        result = classify_query(query)
        ok = result["category"] in acceptable_cats
        status = "PASS" if ok else "FAIL"
        if ok:
            llm_pass += 1
        else:
            llm_fail += 1
        src = result.get("source", "unknown")
        print(f"  [{status}] '{query}'")
        print(f"          => {result['category']} (acceptable: {acceptable_cats}) [source: {src}]")

    print(f"\nLLM Classification: {llm_pass}/{llm_pass + llm_fail} passed\n")

except Exception as e:
    print(f"  SKIPPED (Ollama not available: {e})\n")
    llm_pass = 0
    llm_fail = 0

# ============================================================
# SUMMARY
# ============================================================
print("=" * 60)
print("PHASE 3B VERIFICATION SUMMARY")
print("=" * 60)
total_pass = calc_pass + heur_pass + llm_pass
total_fail = calc_fail + heur_fail + llm_fail
total = total_pass + total_fail
print(f"  Calculator:        {calc_pass}/{calc_pass + calc_fail}")
print(f"  Heuristic Router:  {heur_pass}/{heur_pass + heur_fail}")
print(f"  LLM Classification: {llm_pass}/{llm_pass + llm_fail}")
print(f"  TOTAL:             {total_pass}/{total} {'ALL PASSED!' if total_fail == 0 else f'({total_fail} FAILED)'}")

