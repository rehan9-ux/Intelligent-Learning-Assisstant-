"""
ILA Execution Router (Phase 3B)
Routes classified queries to appropriate execution paths:
Standard RAG, Safe Calculator, Dual-RAG Comparative, Inference, Code, or Limitation.
"""

import json
import requests
from typing import Dict, Any, List, Optional, Generator

from core.config import (
    OLLAMA_BASE_URL,
    OLLAMA_LLM_MODEL,
    TOP_K_RESULTS,
    MAX_DISTANCE_THRESHOLD
)
from core.ingest import query_vector_store
from core.rag import format_retrieved_context, query_rag, query_rag_stream
from core.router import classify_query
from core.calculator import safe_eval, extract_direct_math_expression
from core.prompts import (
    DEFAULT_SYSTEM_PROMPT,
    build_adaptive_system_prompt,
    build_comparative_prompt,
    build_calculation_prompt,
    build_inference_prompt,
    build_code_prompt,
    build_rag_user_prompt
)


def _call_ollama_generate(prompt: str, system_prompt: str = DEFAULT_SYSTEM_PROMPT, temperature: float = 0.3) -> str:
    """Helper for synchronous Ollama generation."""
    url = f"{OLLAMA_BASE_URL}/api/generate"
    payload = {
        "model": OLLAMA_LLM_MODEL,
        "prompt": prompt,
        "system": system_prompt,
        "stream": False,
        "options": {
            "temperature": temperature,
            "num_predict": 700
        }
    }
    resp = requests.post(url, json=payload, timeout=120)
    if resp.status_code == 200:
        return resp.json().get("response", "").strip()
    return f"Ollama generation error ({resp.status_code}): {resp.text}"


def _stream_ollama_generate(prompt: str, system_prompt: str = DEFAULT_SYSTEM_PROMPT, temperature: float = 0.3) -> Generator[str, None, None]:
    """Helper for streaming Ollama generation."""
    url = f"{OLLAMA_BASE_URL}/api/generate"
    payload = {
        "model": OLLAMA_LLM_MODEL,
        "prompt": prompt,
        "system": system_prompt,
        "stream": True,
        "options": {
            "temperature": temperature,
            "num_predict": 700
        }
    }
    resp = requests.post(url, json=payload, stream=True, timeout=120)
    if resp.status_code != 200:
        yield f"Error connecting to local LLM ({resp.status_code})"
        return

    for line in resp.iter_lines():
        if line:
            chunk = json.loads(line.decode("utf-8"))
            token = chunk.get("response", "")
            if token:
                yield token
            if chunk.get("done", False):
                break


def _handle_calculation(
    query: str,
    classification: Dict[str, Any],
    student_profile: Optional[Dict[str, Any]] = None,
    source_filter: Optional[str] = None
) -> Dict[str, Any]:
    """
    Handles CALCULATION queries:
    0. Fast-path: If query is a direct arithmetic/math expression (e.g. '3+5'),
       evaluates it instantly (<1ms) via AST safe_eval without LLM or PDF lookup.
    1. Otherwise, retrieves formula from notes (optionally filtered by source_file).
    2. Uses AST safe_eval to compute the numerical result.
    3. LLM formats grounded step-by-step solution.
    """
    direct_expr = extract_direct_math_expression(query)
    if direct_expr:
        calc_res = safe_eval(direct_expr)
        if calc_res.get("success"):
            result_val = calc_res["result"]
            answer = (
                f"**Expression:** `{direct_expr}`\n\n"
                f"**Result:** **{result_val}**\n\n"
                f"*(Evaluated directly in <1 ms by ILA Safe AST Calculator)*"
            )
            return {
                "answer": answer,
                "category": "CALCULATION",
                "entities": classification,
                "execution_path": "Direct Math -> SafeCalculator (<1ms)",
                "sources": [],
                "context_used": "",
                "is_grounded": True,
                "calculation_data": calc_res
            }

    target = classification.get("target_concept") or query
    formula_name = classification.get("formula_name") or target
    variables = classification.get("variables", {})

    # Retrieve formula chunks from notes
    search_q = f"formula equation {formula_name} {target}"
    chunks = query_vector_store(search_q, top_k=TOP_K_RESULTS, source_filter=source_filter)
    context_str, sources = format_retrieved_context(chunks)

    # Common formula extraction / derivation logic
    formula_expr = ""
    # Check for known physical formulas in notes
    q_lower = (query + " " + (classification.get("target_concept") or "")).lower()
    
    if "force" in q_lower or ("m" in variables and "a" in variables):
        formula_expr = "m * a"
        formula_display = "F = m * a"
    elif "work" in q_lower or ("f" in variables and "d" in variables):
        formula_expr = "f * d"
        formula_display = "W = F * d"
    elif "kinetic energy" in q_lower or ("m" in variables and "v" in variables):
        formula_expr = "0.5 * m * (v ** 2)"
        formula_display = "KE = 0.5 * m * v^2"
    elif "support" in q_lower and ("count" in variables or "x" in variables):
        formula_expr = "count / total" if "count" in variables and "total" in variables else "x / total"
        formula_display = "Support(X) = count(X) / total"
    else:
        # Generic variable multiplication if 2 variables provided
        var_keys = list(variables.keys())
        if len(var_keys) == 2:
            formula_expr = f"{var_keys[0]} * {var_keys[1]}"
            formula_display = f"{var_keys[0]} * {var_keys[1]}"
        else:
            formula_display = formula_name or "Formula from notes"

    calc_res = safe_eval(formula_expr, variables) if formula_expr else {"success": False, "result": None, "error": "Could not identify formula structure"}

    calc_prompt = build_calculation_prompt(
        context_passages=context_str,
        question=query,
        formula=formula_display,
        variables=variables,
        computed_result=calc_res.get("result"),
        calc_success=calc_res.get("success", False),
        calc_error=calc_res.get("error")
    )

    system_prompt = build_adaptive_system_prompt(
        level=student_profile.get("level", "intermediate") if student_profile else "intermediate",
        weak_topics=student_profile.get("weak_topics", []) if student_profile else [],
        explanation_style=student_profile.get("explanation_style", "step-by-step") if student_profile else "step-by-step"
    )

    answer = _call_ollama_generate(calc_prompt, system_prompt=system_prompt)

    return {
        "answer": answer,
        "category": "CALCULATION",
        "entities": classification,
        "execution_path": "RAG -> SafeCalculator -> LLM",
        "sources": sources,
        "context_used": context_str,
        "is_grounded": True,
        "calculation_data": calc_res
    }


def _handle_comparative(
    query: str,
    classification: Dict[str, Any],
    student_profile: Optional[Dict[str, Any]] = None,
    source_filter: Optional[str] = None
) -> Dict[str, Any]:
    """
    Handles COMPARATIVE_ANALYSIS queries via Dual-RAG:
    Performs 2 separate retrieval calls for both targets, then synthesizes side-by-side comparison.
    Optionally restricted to a specific source PDF.
    """
    targets = classification.get("comparison_targets", [])
    if len(targets) >= 2:
        concept_a, concept_b = targets[0], targets[1]
    else:
        # Split query heuristically
        parts = [p.strip() for p in query.replace("versus", "vs").replace("difference between", "").split(" vs ") if p.strip()]
        if len(parts) >= 2:
            concept_a, concept_b = parts[0], parts[1]
        else:
            concept_a, concept_b = "Concept A", "Concept B"

    # Dual RAG retrieval
    chunks_a = query_vector_store(concept_a, top_k=2, source_filter=source_filter)
    chunks_b = query_vector_store(concept_b, top_k=2, source_filter=source_filter)

    context_a, sources_a = format_retrieved_context(chunks_a)
    context_b, sources_b = format_retrieved_context(chunks_b)

    all_sources = sources_a + [s for s in sources_b if (s["source_file"], s["page_number"]) not in [(x["source_file"], x["page_number"]) for x in sources_a]]

    comp_prompt = build_comparative_prompt(
        context_a=context_a,
        context_b=context_b,
        concept_a=concept_a,
        concept_b=concept_b,
        question=query
    )

    system_prompt = build_adaptive_system_prompt(
        level=student_profile.get("level", "intermediate") if student_profile else "intermediate",
        weak_topics=student_profile.get("weak_topics", []) if student_profile else [],
        explanation_style="concise"
    )

    answer = _call_ollama_generate(comp_prompt, system_prompt=system_prompt)

    return {
        "answer": answer,
        "category": "COMPARATIVE_ANALYSIS",
        "entities": classification,
        "execution_path": "Dual-RAG (2x Retrieval) -> LLM Synthesis",
        "sources": all_sources,
        "context_used": f"Target A: {context_a}\n\nTarget B: {context_b}",
        "is_grounded": True
    }


def execute(
    query: str,
    student_profile: Optional[Dict[str, Any]] = None,
    source_filter: Optional[str] = None,
    conversation_history: Optional[str] = None
) -> Dict[str, Any]:
    """
    Synchronous Master Execution Router (Phase 3B):
    1. Classifies query into one of the 9 categories.
    2. Routes to appropriate execution handler (optionally filtered by source_file).
    3. Logs decision and returns rich response dict.
    """
    clean_q = query.strip()
    if not clean_q:
        return {
            "answer": "Please enter a question.",
            "category": "INSUFFICIENT_CONTEXT",
            "execution_path": "Direct -> Validation",
            "sources": [],
            "is_grounded": False
        }

    # 1. Classify Query
    classification = classify_query(clean_q)
    category = classification.get("category", "CONCEPTUAL_EXPLANATION")

    # 2. Route based on Category
    if category == "CALCULATION":
        return _handle_calculation(clean_q, classification, student_profile, source_filter=source_filter)

    elif category == "COMPARATIVE_ANALYSIS":
        return _handle_comparative(clean_q, classification, student_profile, source_filter=source_filter)

    elif category == "INFERENCE_REASONING":
        chunks = query_vector_store(clean_q, top_k=TOP_K_RESULTS, source_filter=source_filter)
        context_str, sources = format_retrieved_context(chunks)
        prompt = build_inference_prompt(context_str, clean_q)
        answer = _call_ollama_generate(prompt)
        return {
            "answer": answer,
            "category": category,
            "entities": classification,
            "execution_path": "RAG -> Deductive Reasoning LLM",
            "sources": sources,
            "context_used": context_str,
            "is_grounded": True
        }

    elif category == "CODE_PROBLEM":
        chunks = query_vector_store(clean_q, top_k=TOP_K_RESULTS, source_filter=source_filter)
        context_str, sources = format_retrieved_context(chunks)
        prompt = build_code_prompt(context_str, clean_q)
        answer = _call_ollama_generate(prompt)
        return {
            "answer": answer,
            "category": category,
            "entities": classification,
            "execution_path": "RAG -> Code Assistant LLM",
            "sources": sources,
            "context_used": context_str,
            "is_grounded": True
        }

    elif category == "INSUFFICIENT_CONTEXT":
        refusal = f"Based on '{source_filter}', I don't have enough information to answer this question." if source_filter else "Based on your uploaded study materials, I don't have enough information to answer this question. Please upload notes covering this topic or ask about topics present in your library."
        return {
            "answer": refusal,
            "category": category,
            "entities": classification,
            "execution_path": "Limitation Handler (Bypass LLM)",
            "sources": [],
            "context_used": "",
            "is_grounded": False
        }

    elif category == "EXAM_PREP":
        return {
            "answer": "I see you would like practice questions or exam preparation! Phase 4 (Quiz Generation & Bayesian Knowledge Tracing) is dedicated to generating interactive multiple-choice practice quizzes from your notes. In the meantime, feel free to ask conceptual, factual, or calculation practice questions!",
            "category": category,
            "entities": classification,
            "execution_path": "Exam Prep Hook (Routes to Phase 4)",
            "sources": [],
            "context_used": "",
            "is_grounded": True
        }

    else:
        # FACTUAL_RETRIEVAL, CONCEPTUAL_EXPLANATION, MULTI_STEP (Default Phase 3 RAG)
        rag_res = query_rag(clean_q, student_profile=student_profile, source_filter=source_filter)
        rag_res["category"] = category
        rag_res["entities"] = classification
        rag_res["execution_path"] = f"Standard RAG ({category})"
        return rag_res


def execute_stream(
    query: str,
    student_profile: Optional[Dict[str, Any]] = None,
    source_filter: Optional[str] = None,
    conversation_history: Optional[str] = None
) -> Generator[Dict[str, Any], None, None]:
    """
    Streaming Execution Router for Streamlit UI and interactive CLI:
    Yields:
      1. {"type": "metadata", "category": category, "path": path, "classification": dict}
      2. {"type": "token", "token": str} (repeated for each token)
      3. {"type": "sources", "sources": list}
    """
    clean_q = query.strip()
    if not clean_q:
        yield {"type": "token", "token": "Please enter a question."}
        return

    # 1. Classify
    classification = classify_query(clean_q)
    category = classification.get("category", "CONCEPTUAL_EXPLANATION")

    yield {
        "type": "metadata",
        "category": category,
        "classification": classification
    }

    # 2. Check for limitation or exam prep
    if category == "INSUFFICIENT_CONTEXT":
        msg = f"Based on '{source_filter}', I don't have enough information to answer this question. Please upload notes or select 'All Uploaded Notes'." if source_filter else "Based on your uploaded study materials, I don't have enough information to answer this question. Please upload notes covering this topic."
        for word in msg.split(" "):
            yield {"type": "token", "token": word + " "}
        return

    if category == "EXAM_PREP":
        msg = "I see you would like practice questions! Phase 4 (Quiz Generation & Bayesian Knowledge Tracing) will generate interactive quizzes. In the meantime, feel free to ask conceptual, factual, or calculation questions!"
        for word in msg.split(" "):
            yield {"type": "token", "token": word + " "}
        return

    # 3. Calculation streaming
    if category == "CALCULATION":
        calc_result = _handle_calculation(clean_q, classification, student_profile, source_filter=source_filter)
        yield {"type": "token", "token": calc_result["answer"]}
        yield {"type": "sources", "sources": calc_result["sources"]}
        return

    # 4. Comparative streaming
    if category == "COMPARATIVE_ANALYSIS":
        comp_result = _handle_comparative(clean_q, classification, student_profile, source_filter=source_filter)
        yield {"type": "token", "token": comp_result["answer"]}
        yield {"type": "sources", "sources": comp_result["sources"]}
        return

    # 5. Standard or specialized prompt RAG streaming
    chunks = query_vector_store(clean_q, top_k=TOP_K_RESULTS, source_filter=source_filter)
    best_dist = chunks[0]["distance"] if chunks else 999.0

    if not chunks or best_dist > MAX_DISTANCE_THRESHOLD:
        refusal_text = f"Based on '{source_filter}', I couldn't find relevant content regarding this question. Please upload additional notes or select 'All Uploaded Notes'." if source_filter else "Based on your uploaded material, I don't have enough information to answer this topic."
        yield {"type": "token", "token": refusal_text}
        return

    context_str, sources = format_retrieved_context(chunks)

    if category == "INFERENCE_REASONING":
        user_prompt = build_inference_prompt(context_str, clean_q)
    elif category == "CODE_PROBLEM":
        user_prompt = build_code_prompt(context_str, clean_q)
    else:
        user_prompt = build_rag_user_prompt(context_str, clean_q, conversation_history=conversation_history)

    target_topic = classification.get("target_concept") or ""
    confused_list = student_profile.get("confused_topics", []) if student_profile else []
    is_topic_confused = any(c.lower() in target_topic.lower() or (target_topic and target_topic.lower() in c.lower()) for c in confused_list)

    system_prompt = build_adaptive_system_prompt(
        level=student_profile.get("level", "intermediate") if student_profile else "intermediate",
        weak_topics=student_profile.get("weak_topics", []) if student_profile else [],
        explanation_style=student_profile.get("explanation_style", "analogies") if student_profile else "analogies",
        is_confused=is_topic_confused
    )

    for token in _stream_ollama_generate(user_prompt, system_prompt=system_prompt):
        yield {"type": "token", "token": token}

    yield {"type": "sources", "sources": sources}
