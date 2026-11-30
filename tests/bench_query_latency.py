"""
ILA Response Latency Profiler & Benchmark
Measures the complete end-to-end response time when a user sends a query and ILA answers:
- Routing & Classification Latency
- Query Embedding Latency (nomic-embed-text)
- Vector Store Retrieval Latency (ChromaDB)
- Time To First Token (TTFT) from Qwen3
- Full Token Stream & Total End-to-End Latency
"""

import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

# UTF-8 and unbuffered stdout
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)

import ila_ui.adapter as adapter
from core.router import classify_query as classify_and_route
from core.ingest import generate_embedding, query_vector_store


def profile_query(query: str, student_id: str = "benchmark_student"):
    print("=" * 70)
    print(f"  BENCHMARK QUERY: '{query}'")
    print("=" * 70)

    # 1. Routing & Classification Latency
    t0 = time.perf_counter()
    classification = classify_and_route(query)
    t_route = time.perf_counter() - t0
    category = classification.get("category", "UNKNOWN")
    print(f"  [1] Routing & Intent Classification: {t_route * 1000:.2f} ms (Category: {category})")

    # 2. Embedding Latency
    t0 = time.perf_counter()
    embed = generate_embedding(query)
    t_embed = time.perf_counter() - t0
    print(f"  [2] Query Vector Embedding (nomic-embed-text): {t_embed * 1000:.2f} ms")

    # 3. ChromaDB Retrieval Latency
    t0 = time.perf_counter()
    chunks = query_vector_store(query, top_k=4)
    t_chroma = time.perf_counter() - t0
    print(f"  [3] ChromaDB Vector Search (top_k=4): {t_chroma * 1000:.2f} ms ({len(chunks)} chunks retrieved)")

    # 4. End-to-End Streaming Response Execution
    print(f"\n  [4] Full End-to-End Streaming Execution:")
    t_start = time.perf_counter()
    ttft = None
    token_count = 0
    full_text = ""

    for event in adapter.ask_question_stream(query, student_id=student_id):
        e_type = event.get("type")
        if e_type == "token":
            if ttft is None:
                ttft = time.perf_counter() - t_start
            full_text += event.get("token", "")
            token_count += 1

    t_total = time.perf_counter() - t_start
    throughput = round(token_count / t_total, 1) if t_total > 0 else 0.0

    print(f"      - Time To First Token (TTFT): {ttft * 1000:.2f} ms ({ttft:.2f} s)")
    print(f"      - Total Generated Tokens: {token_count} tokens")
    print(f"      - Generation Speed: {throughput} tokens/second")
    print(f"      - Total Response Time: {t_total:.2f} seconds")
    print(f"\n  ILA Answer Preview:")
    preview = full_text.strip().replace("\n", " ")
    print(f"      \"{preview[:180]}...\"")
    print("=" * 70)
    return {
        "routing_ms": t_route * 1000,
        "embedding_ms": t_embed * 1000,
        "chroma_ms": t_chroma * 1000,
        "ttft_s": ttft,
        "total_s": t_total,
        "throughput": throughput
    }


if __name__ == "__main__":
    profile_query("What is Newton's First Law of Motion?")
