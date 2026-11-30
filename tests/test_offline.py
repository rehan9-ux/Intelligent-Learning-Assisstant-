"""Phase 3B Offline Tests - Calculator + Heuristic Router"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.calculator import safe_eval
from core.router import _heuristic_fallback

print("=" * 50)
print("TEST 1: Safe Calculator")
print("=" * 50)

# Test basic multiplication
r = safe_eval("50 * 4", {})
assert r["success"] and r["result"] == 200.0, f"FAIL: {r}"
print("  [PASS] 50*4 = 200")

# Test KE formula with variables
r = safe_eval("0.5 * m * v**2", {"m": 10, "v": 5})
assert r["success"] and r["result"] == 125.0, f"FAIL: {r}"
print("  [PASS] KE = 0.5*10*5^2 = 125")

# Test sqrt (pythagorean)
r = safe_eval("sqrt(3**2 + 4**2)", {})
assert r["success"] and r["result"] == 5.0, f"FAIL: {r}"
print("  [PASS] sqrt(9+16) = 5")

# Test division by zero
r = safe_eval("10/0", {})
assert not r["success"], f"FAIL: should have failed: {r}"
print("  [PASS] 10/0 blocked safely")

# Test code injection
r = safe_eval("__import__('os')", {})
assert not r["success"], f"FAIL: should have failed: {r}"
print("  [PASS] Code injection blocked")

# Test caret as power
r = safe_eval("2 ^ 3", {})
assert r["success"] and r["result"] == 8.0, f"FAIL: {r}"
print("  [PASS] 2^3 = 8")

# Test modulo
r = safe_eval("100 % 7", {})
assert r["success"] and r["result"] == 2.0, f"FAIL: {r}"
print("  [PASS] 100%%7 = 2")

print("\nCalculator: 7/7 PASSED")

print()
print("=" * 50)
print("TEST 2: Heuristic Fallback Router")
print("=" * 50)

tests = [
    ("Quiz me on Newton's laws", "EXAM_PREP"),
    ("Compare TCP and UDP", "COMPARATIVE_ANALYSIS"),
    ("Calculate the force when mass is 10 kg and acceleration is 5", "CALCULATION"),
    ("Write a Python function for binary search", "CODE_PROBLEM"),
    ("What is photosynthesis?", "CONCEPTUAL_EXPLANATION"),
]

for q, expected in tests:
    r = _heuristic_fallback(q)
    assert r["category"] == expected, f"FAIL: got {r['category']}, expected {expected}"
    print(f"  [PASS] '{q}' => {expected}")

print("\nHeuristic Router: 5/5 PASSED")
print()
print("=" * 50)
print("OFFLINE TESTS COMPLETE: 12/12 PASSED")
print("=" * 50)
