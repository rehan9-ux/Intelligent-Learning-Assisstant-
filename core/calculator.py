"""
ILA Safe Calculator (AST-based Mathematical Evaluation)
Evaluates numerical expressions safely without using raw eval().
Grounded in formulas retrieved from student study notes.
"""

import ast
import math
import operator
import re
from typing import Dict, Any, Union, Optional

# Supported operators mapping
OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}

# Whitelist of allowed mathematical functions
ALLOWED_FUNCTIONS = {
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "log": math.log,
    "log10": math.log10,
    "exp": math.exp,
    "abs": abs,
    "round": round,
    "pow": math.pow,
    "pi": math.pi,
    "e": math.e,
}


class SafeMathEvaluator(ast.NodeVisitor):
    """
    Safely evaluates an AST expression containing arithmetic and mathematical functions.
    Rejects any statements, imports, lookups, attributes, or unapproved operations.
    """

    def __init__(self, variables: Optional[Dict[str, Union[int, float]]] = None):
        self.variables = variables or {}

    def visit(self, node: ast.AST) -> Union[int, float]:
        method = "visit_" + node.__class__.__name__
        visitor = getattr(self, method, self.generic_visit)
        return visitor(node)

    def generic_visit(self, node: ast.AST):
        raise ValueError(f"Unsupported expression element: {node.__class__.__name__}")

    def visit_Expression(self, node: ast.Expression) -> Union[int, float]:
        return self.visit(node.body)

    def visit_Constant(self, node: ast.Constant) -> Union[int, float]:
        if isinstance(node.value, (int, float)):
            return node.value
        raise ValueError(f"Unsupported constant type: {type(node.value)}")

    def visit_Num(self, node: ast.Num) -> Union[int, float]:  # For Python < 3.8 backwards compatibility
        return node.n

    def visit_Name(self, node: ast.Name) -> Union[int, float]:
        # Variable name lookup
        name = node.id
        if name in self.variables:
            val = self.variables[name]
            if isinstance(val, (int, float)):
                return val
            try:
                return float(val)
            except (ValueError, TypeError):
                raise ValueError(f"Variable '{name}' value cannot be converted to float: {val}")
        elif name in ALLOWED_FUNCTIONS and isinstance(ALLOWED_FUNCTIONS[name], (int, float)):
            return ALLOWED_FUNCTIONS[name]
        raise ValueError(f"Undefined variable or constant: '{name}'")

    def visit_BinOp(self, node: ast.BinOp) -> Union[int, float]:
        op_type = type(node.op)
        if op_type not in OPERATORS:
            raise ValueError(f"Unsupported operator: {op_type.__name__}")
        left = self.visit(node.left)
        right = self.visit(node.right)
        
        # Division by zero protection
        if op_type in (ast.Div, ast.FloorDiv, ast.Mod) and right == 0:
            raise ZeroDivisionError("Division by zero in mathematical expression.")
            
        return OPERATORS[op_type](left, right)

    def visit_UnaryOp(self, node: ast.UnaryOp) -> Union[int, float]:
        op_type = type(node.op)
        if op_type not in OPERATORS:
            raise ValueError(f"Unsupported unary operator: {op_type.__name__}")
        operand = self.visit(node.operand)
        return OPERATORS[op_type](operand)

    def visit_Call(self, node: ast.Call) -> Union[int, float]:
        # Function call handling (e.g. sqrt(16))
        if not isinstance(node.func, ast.Name):
            raise ValueError("Only standard mathematical function calls are permitted.")
        func_name = node.func.id
        if func_name not in ALLOWED_FUNCTIONS or not callable(ALLOWED_FUNCTIONS[func_name]):
            raise ValueError(f"Function '{func_name}' is not in the allowed math whitelist.")
        
        args = [self.visit(arg) for arg in node.args]
        return ALLOWED_FUNCTIONS[func_name](*args)


def safe_eval(formula: str, variables: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Safely evaluates a mathematical formula using Python AST without using eval().
    
    Args:
        formula: Formula string, e.g. "m * a" or "(v - u) / t" or "sqrt(x**2 + y**2)"
        variables: Dict of variable values, e.g. {"m": 1000, "a": 2.5}
        
    Returns:
        Dict with status, result float, and any error message.
    """
    if not formula or not formula.strip():
        return {"success": False, "error": "Empty formula provided", "result": None}

    # Normalize common notation: replace ^ with **
    normalized = formula.strip().replace("^", "**")

    try:
        parsed = ast.parse(normalized, mode="eval")
        evaluator = SafeMathEvaluator(variables=variables or {})
        result = evaluator.visit(parsed)
        
        # Round very close floats to avoid IEEE 754 precision artifacts like 2.0000000000000004
        if isinstance(result, float):
            result = round(result, 6)
            if result.is_integer():
                result = int(result)
                
        return {
            "success": True,
            "formula": formula,
            "variables": variables or {},
            "result": result,
            "error": None
        }
    except Exception as e:
        return {
            "success": False,
            "formula": formula,
            "variables": variables or {},
            "result": None,
            "error": str(e)
        }


def extract_direct_math_expression(query: str) -> Optional[str]:
    """
    Extracts a standalone arithmetic/math expression from a user query if present
    (e.g., '3+5', 'calculate 25 * 48 + 120', 'what is sqrt(144)?').
    Returns the normalized expression string if it evaluates cleanly without
    external variables, or None if the query is a word problem / conceptual question.
    """
    if not query or not query.strip():
        return None

    candidate = query.strip()
    # Strip common natural-language prefixes and trailing punctuation
    candidate = re.sub(
        r'^(?:please\s+)?(?:calculate|compute|evaluate|solve|find|what\s+is|what\'s)\s+',
        '',
        candidate,
        flags=re.IGNORECASE,
    ).strip()
    candidate = candidate.rstrip('?=.! ').strip()

    if not candidate:
        return None

    # Must contain at least one arithmetic operator or allowed math function call
    has_op = bool(re.search(r'[\+\-\*\/\^%]', candidate))
    has_func = any(fn in candidate.lower() for fn in ALLOWED_FUNCTIONS if callable(ALLOWED_FUNCTIONS[fn]))
    if not (has_op or has_func):
        return None

    # Reject if it still contains words outside allowed math functions/constants
    tokens = re.findall(r'[a-zA-Z_]+', candidate)
    for tok in tokens:
        if tok.lower() not in ALLOWED_FUNCTIONS:
            return None

    res = safe_eval(candidate, variables={})
    if res.get("success"):
        return candidate
    return None
