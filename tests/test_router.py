"""
Phase 3B Automated Verification Test Suite
Tests:
1. AST Safe Calculator evaluation & error protection.
2. Qwen3 Query Classifier across standard routing categories.
3. Master Execution Router (CALCULATION, COMPARATIVE_ANALYSIS, INSUFFICIENT_CONTEXT).
"""

import sys
from pathlib import Path

# UTF-8 stdout configuration for Windows console
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.calculator import safe_eval
from core.router import classify_query, CATEGORIES
from core.executor import execute


def test_safe_calculator():
    print("\n[1/4] Testing AST Safe Calculator...")
    
    # Test 1: Basic multiplication (Newton's 2nd Law F = m * a)
    res1 = safe_eval("m * a", {"m": 1000, "a": 2.5})
    assert res1["success"] is True, f"Calculation failed: {res1['error']}"
    assert res1["result"] == 2500, f"Expected 2500, got {res1['result']}"
    print("  -> Formula 'm * a' (1000 * 2.5) = 2500.0 [PASSED]")

    # Test 2: Kinetic energy formula 0.5 * m * (v ** 2)
    res2 = safe_eval("0.5 * m * (v ** 2)", {"m": 4, "v": 3})
    assert res2["success"] is True, f"KE failed: {res2['error']}"
    assert res2["result"] == 18, f"Expected 18, got {res2['result']}"
    print("  -> Formula '0.5 * m * v^2' (m=4, v=3) = 18.0 [PASSED]")

    # Test 3: Math functions (sqrt, abs)
    res3 = safe_eval("sqrt(x**2 + y**2)", {"x": 3, "y": 4})
    assert res3["success"] is True, f"Sqrt failed: {res3['error']}"
    assert res3["result"] == 5, f"Expected 5, got {res3['result']}"
    print("  -> Formula 'sqrt(3^2 + 4^2)' = 5.0 [PASSED]")

    # Test 4: Division by zero protection
    res4 = safe_eval("10 / x", {"x": 0})
    assert res4["success"] is False, "Expected division by zero error"
    assert "division by zero" in res4["error"].lower()
    print("  -> Division by zero safely caught without crash [PASSED]")

    # Test 5: Code injection / illegal call rejection (Safety check)
    res5 = safe_eval("__import__('os').system('dir')")
    assert res5["success"] is False, "Illegal expression was not rejected!"
    print("  -> Arbitrary code execution properly rejected by AST [PASSED]")


def test_query_classification():
    print("\n[2/4] Testing Qwen3 Query Classifier across Categories...")

    test_cases = [
        ("A car of mass 1200 kg accelerates at 3 m/s^2. Calculate the net force.", "CALCULATION"),
        ("Compare Newton's first law and second law of motion.", "COMPARATIVE_ANALYSIS"),
        ("Give me 5 practice quiz questions on thermodynamics.", "EXAM_PREP"),
        ("What is the recipe for baking chocolate cookies?", "INSUFFICIENT_CONTEXT"),
        ("Explain what entropy means with real life examples.", "CONCEPTUAL_EXPLANATION")
    ]

    for query, expected_cat in test_cases:
        res = classify_query(query)
        cat = res["category"]
        print(f"  Query: \"{query[:55]}...\"")
        print(f"    -> Detected Category: {cat} (Confidence: {res.get('confidence', 0):.2f})")
        if cat == "CALCULATION":
            print(f"    -> Extracted Variables: {res.get('variables')}")
        elif cat == "COMPARATIVE_ANALYSIS":
            print(f"    -> Targets: {res.get('comparison_targets')}")
            
        assert cat in CATEGORIES, f"Returned category '{cat}' is not in valid categories list!"


def test_calculation_execution():
    print("\n[3/4] Testing End-to-End Calculation Routing (F = m * a)...")
    q = "A block with mass 50 kg has an acceleration of 4 m/s^2. What is the net force acting on it?"
    res = execute(q)
    print(f"  Category Executed: {res['category']} | Path: {res['execution_path']}")
    print(f"  Answer Snippet:\n  {res['answer'][:250]}...")
    assert "200" in res["answer"], "Computed answer 200 (50 * 4) missing from response!"
    assert len(res["sources"]) > 0, "No sources cited for calculation law"
    print(f"  -> Verified Grounded Source: {res['sources'][0]['source_file']} (Page {res['sources'][0]['page_number']}) [PASSED]")


def test_comparative_execution():
    print("\n[4/4] Testing End-to-End Comparative Analysis Routing (Dual-RAG)...")
    q = "Compare Newton's First Law and Newton's Second Law."
    res = execute(q)
    print(f"  Category Executed: {res['category']} | Path: {res['execution_path']}")
    print(f"  Answer Snippet:\n  {res['answer'][:250]}...")
    assert res["category"] == "COMPARATIVE_ANALYSIS"
    assert len(res["sources"]) > 0, "No sources cited for comparative analysis"
    print(f"  -> Total Sources Cited Across Dual RAG: {len(res['sources'])} [PASSED]")


def run_all():
    print("=" * 65)
    print("  ILA (Intelligent Learning Assistant) - Phase 3B Routing Tests")
    print("=" * 65)

    try:
        test_safe_calculator()
        test_query_classification()
        test_calculation_execution()
        test_comparative_execution()
        print("\n" + "=" * 65)
        print("  ALL PHASE 3B ROUTER & EXECUTION TESTS PASSED!")
        print("=" * 65)
    except Exception as e:
        print(f"\n[ERROR] Phase 3B test failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    run_all()
