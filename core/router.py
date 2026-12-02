"""
ILA Query Classifier & Router (Phase 3B & Phase 5 Performance Optimization)
Uses fast heuristic routing for instant classification (<1ms) and Qwen3 /api/chat
with think=False and format=json for ambiguous queries (<1.5s).
"""

import json
import re
import requests
from typing import Dict, Any, List, Optional

from core.config import OLLAMA_BASE_URL, OLLAMA_LLM_MODEL
from core.prompts import CLASSIFIER_PROMPT

# The 9 Standard Routing Categories from ILA_Updated_Workflow.pdf
CATEGORIES = [
    "FACTUAL_RETRIEVAL",
    "CONCEPTUAL_EXPLANATION",
    "INFERENCE_REASONING",
    "CALCULATION",
    "CODE_PROBLEM",
    "COMPARATIVE_ANALYSIS",
    "MULTI_STEP",
    "INSUFFICIENT_CONTEXT",
    "EXAM_PREP"
]

VALID_CATEGORIES_SET = set(CATEGORIES)


def fast_heuristic_classify(query: str) -> Optional[Dict[str, Any]]:
    """
    High-speed heuristic router. Evaluates pattern matches in <1ms.
    Returns structured classification dict if a confident match is found,
    or None if ambiguous (delegating to LLM).
    """
    clean_q = query.strip()
    q_lower = clean_q.lower()
    if not clean_q:
        return _heuristic_fallback(query)

    # 1. Exam Prep / Quizzes
    if any(k in q_lower for k in ["quiz", "test me", "flashcard", "practice question", "mcq", "test my knowledge", "generate quiz"]):
        # Extract target topic if available
        topic = clean_q
        topic_match = re.search(r'(?:quiz|test|questions?)\s+(?:on|about|for)\s+(.*)', clean_q, re.IGNORECASE)
        if topic_match:
            topic = topic_match.group(1).strip()
        return {
            "category": "EXAM_PREP",
            "confidence": 0.95,
            "target_concept": topic,
            "comparison_targets": [],
            "formula_name": None,
            "variables": {},
            "source": "fast_heuristic"
        }

    # 2. Comparative Analysis
    comp_keywords = ["difference between", "compare", "versus", " vs.", " vs ", "contrast", "differ from"]
    if any(k in q_lower for k in comp_keywords):
        targets = []
        # Pattern A: difference between X and Y
        m1 = re.search(r'difference between\s+(.*?)\s+(?:and|with|to)\s+(.*)', clean_q, re.IGNORECASE)
        if m1:
            targets = [m1.group(1).strip(), m1.group(2).strip()]
        else:
            # Pattern B: compare X and Y / compare X with Y
            m2 = re.search(r'compare\s+(.*?)\s+(?:and|with|to|vs\.?)\s+(.*)', clean_q, re.IGNORECASE)
            if m2:
                targets = [m2.group(1).strip(), m2.group(2).strip()]
            else:
                # Pattern C: X vs Y
                m3 = re.search(r'(.*?)\s+(?:vs\.?|versus)\s+(.*)', clean_q, re.IGNORECASE)
                if m3:
                    targets = [m3.group(1).strip(), m3.group(2).strip()]

        # Clean punctuation from targets
        cleaned_targets = [re.sub(r'[\?\.\!]$', '', t).strip() for t in targets if t.strip()]

        return {
            "category": "COMPARATIVE_ANALYSIS",
            "confidence": 0.95,
            "target_concept": clean_q,
            "comparison_targets": cleaned_targets,
            "formula_name": None,
            "variables": {},
            "source": "fast_heuristic"
        }

    # 3. Calculation / Numerical
    from core.calculator import extract_direct_math_expression
    has_numbers = bool(re.search(r'\d+', clean_q))
    has_math_expr = bool(re.search(r'\d\s*[\+\-\*\/\^%]\s*[\(\d]', clean_q)) or (extract_direct_math_expression(clean_q) is not None)
    calc_words = [
        "calculate", "compute", "solve", "evaluate", "find the", "net force",
        "acceleration", "speed", "velocity", "kinetic energy", "work done",
        "formula", "mass of", "kg", "m/s"
    ]
    if has_numbers and (has_math_expr or any(k in q_lower for k in calc_words)):
        variables = {}
        # Try extracting named variables
        m_match = re.search(r'(?:mass|m)\s*(?:of|=|:|\bis\b)?\s*(\d+(?:\.\d+)?)\s*(?:kg|g)?', clean_q, re.IGNORECASE)
        if m_match:
            variables["m"] = float(m_match.group(1))

        a_match = re.search(r'(?:acceleration|accel|a)\s*(?:of|=|:|\bis\b)?\s*(\d+(?:\.\d+)?)\s*(?:m/s\^?2)?', clean_q, re.IGNORECASE)
        if a_match:
            variables["a"] = float(a_match.group(1))

        v_match = re.search(r'(?:velocity|speed|v)\s*(?:of|=|:|\bis\b)?\s*(\d+(?:\.\d+)?)\s*(?:m/s)?', clean_q, re.IGNORECASE)
        if v_match:
            variables["v"] = float(v_match.group(1))

        f_match = re.search(r'(?:force|f)\s*(?:of|=|:|\bis\b)?\s*(\d+(?:\.\d+)?)\s*(?:n)?', clean_q, re.IGNORECASE)
        if f_match:
            variables["f"] = float(f_match.group(1))

        # Fallback numbers if none named
        all_numbers = [float(n) for n in re.findall(r'[-+]?\d*\.\d+|\d+', clean_q)]
        if not variables and all_numbers:
            variables = {f"val_{i+1}": n for i, n in enumerate(all_numbers)}

        formula_name = "F = m * a" if ("m" in variables and "a" in variables) else None

        return {
            "category": "CALCULATION",
            "confidence": 0.90,
            "target_concept": clean_q,
            "comparison_targets": [],
            "formula_name": formula_name,
            "variables": variables,
            "source": "fast_heuristic"
        }

    # 4. Code / Programming Problem
    if any(k in q_lower for k in ["code", "python", "function", "def ", "class ", "debug", "algorithm", "implement", "syntax error"]):
        return {
            "category": "CODE_PROBLEM",
            "confidence": 0.90,
            "target_concept": clean_q,
            "comparison_targets": [],
            "formula_name": None,
            "variables": {},
            "source": "fast_heuristic"
        }

    # 5. Out of syllabus / Insufficient context
    insufficient_words = [
        "recipe", "chocolate cookies", "bake", "baking", "weather", "tell me a joke",
        "movie", "president of", "who won the match", "restaurant", "song lyrics",
        "hello", "hi", "hey", "how are you"
    ]
    if any(k in q_lower for k in insufficient_words):
        return {
            "category": "INSUFFICIENT_CONTEXT",
            "confidence": 0.95,
            "target_concept": clean_q,
            "comparison_targets": [],
            "formula_name": None,
            "variables": {},
            "source": "fast_heuristic"
        }

    # 6. Conceptual Explanation
    concept_triggers = ["why is", "why does", "how does", "explain", "walk me through", "intuition behind", "describe the mechanism"]
    if any(q_lower.startswith(t) or f" {t}" in q_lower for t in concept_triggers):
        return {
            "category": "CONCEPTUAL_EXPLANATION",
            "confidence": 0.88,
            "target_concept": clean_q,
            "comparison_targets": [],
            "formula_name": None,
            "variables": {},
            "source": "fast_heuristic"
        }

    # 7. Factual Retrieval
    factual_triggers = ["what is", "define", "who discovered", "who invented", "state the", "when did", "what does", "name the", "list the"]
    if any(q_lower.startswith(t) for t in factual_triggers):
        return {
            "category": "FACTUAL_RETRIEVAL",
            "confidence": 0.88,
            "target_concept": clean_q,
            "comparison_targets": [],
            "formula_name": None,
            "variables": {},
            "source": "fast_heuristic"
        }

    # Ambiguous - delegate to LLM
    return None


def _heuristic_fallback(query: str) -> Dict[str, Any]:
    """Fallback if both fast heuristic and LLM classifier are inconclusive."""
    return {
        "category": "CONCEPTUAL_EXPLANATION",
        "confidence": 0.60,
        "target_concept": query.strip(),
        "comparison_targets": [],
        "formula_name": None,
        "variables": {},
        "source": "heuristic_fallback"
    }


def _llm_classify(query: str, timeout: int = 25) -> Optional[Dict[str, Any]]:
    """
    Invokes Qwen3 /api/chat with think=False and format=json for speed and reliability.
    Runs in ~1-2 seconds with zero reasoning tokens.
    """
    clean_q = query.strip()
    url = f"{OLLAMA_BASE_URL}/api/chat"
    user_prompt = f"Student Query to Classify: \"{clean_q}\""

    payload = {
        "model": OLLAMA_LLM_MODEL,
        "messages": [
            {"role": "system", "content": CLASSIFIER_PROMPT},
            {"role": "user", "content": user_prompt}
        ],
        "format": "json",
        "think": False,
        "stream": False,
        "options": {
            "temperature": 0.1,
            "num_predict": 250
        }
    }

    try:
        resp = requests.post(url, json=payload, timeout=timeout)
        if resp.status_code != 200:
            return None

        data_raw = resp.json().get("message", {}).get("content", "").strip()
        data_raw = re.sub(r'<think>.*?</think>', '', data_raw, flags=re.DOTALL).strip()

        # Extract first JSON object
        json_match = re.search(r'(\{.*\})', data_raw, re.DOTALL)
        if json_match:
            data_raw = json_match.group(1)

        data = json.loads(data_raw)
        category = str(data.get("category", "")).strip().upper()

        if category not in VALID_CATEGORIES_SET:
            mapping = {
                "FACTUAL": "FACTUAL_RETRIEVAL",
                "CONCEPTUAL": "CONCEPTUAL_EXPLANATION",
                "INFERENCE": "INFERENCE_REASONING",
                "CODE": "CODE_PROBLEM",
                "COMPARATIVE": "COMPARATIVE_ANALYSIS",
                "INSUFFICIENT": "INSUFFICIENT_CONTEXT",
                "EXAM": "EXAM_PREP",
                "QUIZ": "EXAM_PREP"
            }
            category = mapping.get(category)

        if not category or category not in VALID_CATEGORIES_SET:
            return None

        raw_vars = data.get("variables", {})
        cleaned_vars = {}
        if isinstance(raw_vars, dict):
            for k, v in raw_vars.items():
                try:
                    cleaned_vars[str(k)] = float(v)
                except (ValueError, TypeError):
                    pass

        return {
            "category": category,
            "confidence": float(data.get("confidence", 0.90)),
            "target_concept": data.get("target_concept") or clean_q,
            "comparison_targets": data.get("comparison_targets") or [],
            "formula_name": data.get("formula_name"),
            "variables": cleaned_vars,
            "source": "qwen3_chat_fast"
        }
    except Exception:
        return None


def classify_query(query: str, timeout: int = 25) -> Dict[str, Any]:
    """
    Main Classifier entry point (Phase 3B):
    1. First attempts fast regex/keyword heuristic (<1ms).
    2. If ambiguous, calls Qwen3 /api/chat with think=False (<1.5s).
    3. If LLM fails or times out, safely falls back to heuristic default.
    """
    clean_q = query.strip()
    if not clean_q:
        return _heuristic_fallback(query)

    # 1. Fast Heuristic Route (< 1 ms)
    fast_res = fast_heuristic_classify(clean_q)
    if fast_res is not None:
        return fast_res

    # 2. LLM Route with think=False (< 1.5 s)
    llm_res = _llm_classify(clean_q, timeout=timeout)
    if llm_res is not None:
        return llm_res

    # 3. Safe fallback
    return _heuristic_fallback(clean_q)
