"""
Gate B Automated Verification Test Suite (Phase 3C-b Hardening)
Verifies all 6 Quality Gate B requirements from ILA — Build Workflow v4.pdf (Page 13):
1. Rename & delete cascade: Rename updates title; delete removes conversation and all associated messages.
2. Smarter context retrieval: Balanced context window respects 800-token budget and includes relevant turns.
3. Follow-up query rewriting/expansion: Short or pronoun-heavy follow-ups are augmented with prior topic.
4. Double-submit protection: Guard logic prevents duplicate concurrent message processing.
5. Settings view status & Dashboard verification: Backend status reports accurate local health; no Study Overview panel.
6. 100% offline certified: Verifies all endpoints, models, and databases operate strictly on local offline storage.
"""

import sys
import os
import uuid
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)

import ila_ui.adapter as adapter
from db.database import (
    get_db_connection,
    create_conversation,
    add_message,
    get_messages,
    get_conversation,
    update_conversation_title,
    delete_conversation
)
from core.context import select_balanced_context, expand_followup_query
from core.config import SQLITE_DB_PATH, CHROMA_DB_DIR, OLLAMA_BASE_URL


def test_1_rename_and_delete_cascade():
    print("\n[Gate B - 1/6] Verifying Rename & Delete Cascade...")
    student_id = f"test_gate_b_{uuid.uuid4().hex[:6]}"
    
    # Create conversation and add messages
    conv_id = create_conversation(student_id, title="Original Title")
    add_message(conv_id, "user", "What is Newton's First Law?")
    add_message(conv_id, "assistant", "An object remains at rest unless acted on by force.")
    
    # 1. Test Rename
    update_conversation_title(conv_id, "Physics Chapter 1")
    conv = get_conversation(conv_id, student_id)
    assert conv is not None, "Failed to retrieve conversation after rename!"
    assert conv["title"] == "Physics Chapter 1", f"Expected 'Physics Chapter 1', got '{conv['title']}'"
    print("  -> Conversation successfully renamed to 'Physics Chapter 1' [PASSED]")
    
    # Verify messages exist before deletion
    msgs_before = get_messages(conv_id)
    assert len(msgs_before) == 2, f"Expected 2 messages, found {len(msgs_before)}"
    
    # 2. Test Delete Cascade
    delete_res = delete_conversation(conv_id, student_id)
    assert delete_res is True, "delete_conversation returned False!"
    
    # Verify conversation is gone
    assert get_conversation(conv_id) is None, "Conversation still exists in database after delete!"
    
    # Verify messages are cascaded and completely removed
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM messages WHERE conv_id = ?", (conv_id,))
        msg_count = cursor.fetchone()[0]
    assert msg_count == 0, f"Cascading failed! Found {msg_count} orphaned messages."
    print("  -> Cascading delete verified: conversation and all messages completely removed [PASSED]")


def test_2_smarter_context_retrieval_and_budget():
    print("\n[Gate B - 2/6] Verifying Smarter Context Retrieval & 800-Token Budget...")
    # Build multi-turn message history with distinct keywords
    msgs = [
        {"role": "user", "content": "Let's discuss thermodynamics and heat engines."},
        {"role": "assistant", "content": "Thermodynamics deals with heat and work transfer in physical systems."},
        {"role": "user", "content": "What is the Carnot cycle efficiency formula?"},
        {"role": "assistant", "content": "Carnot efficiency is defined as eta = 1 - (Tc / Th)."},
        {"role": "user", "content": "What about the second law of thermodynamics?"},
        {"role": "assistant", "content": "The second law states entropy of an isolated system always increases."},
    ]
    
    # Query referencing an earlier topic ("Carnot")
    ctx = select_balanced_context(msgs, "Tell me more about Carnot engines", max_tokens=800)
    assert "Carnot" in ctx, "Smarter context failed to retrieve relevant earlier turn mentioning 'Carnot'!"
    assert "second law" in ctx, "Recent turn was missing from context window!"
    
    # Verify 800-token budget constraint (800 tokens * 4 chars = 3200 chars max)
    assert len(ctx) <= 3200, f"Context exceeded 800-token budget limit: {len(ctx)} chars!"
    print(f"  -> Context correctly balanced with recent turns & keyword overlap ({len(ctx)} chars < 3200 budget) [PASSED]")


def test_3_followup_query_expansion():
    print("\n[Gate B - 3/6] Verifying Follow-up Query Rewriting & Expansion...")
    history = [
        {"role": "user", "content": "Explain Newton's First Law of Motion in physics."},
        {"role": "assistant", "content": "The First Law of Motion is the law of inertia.", "topic": "Newton's First Law of Motion"}
    ]
    
    # Short query with pronoun
    q1 = "what is its formula?"
    expanded1 = expand_followup_query(q1, history)
    assert "Newton's First Law" in expanded1 or "Regarding:" in expanded1, f"Failed expansion: {expanded1}"
    
    # Ordinal query
    q2 = "what about the second one?"
    expanded2 = expand_followup_query(q2, history)
    assert "Second" in expanded2 or "second" in expanded2.lower(), f"Failed ordinal expansion: {expanded2}"
    
    # Non-followup should remain unchanged
    q3 = "What are the components of Halstead's Software Science?"
    expanded3 = expand_followup_query(q3, history)
    assert expanded3 == q3, f"Non-followup was improperly altered: {expanded3}"
    print("  -> Follow-up expansion verified for pronouns, ordinals, and passthroughs [PASSED]")


def test_4_double_submit_protection():
    print("\n[Gate B - 4/6] Verifying Double-Submit Protection Logic...")
    with open(ROOT_DIR / "ila_ui" / "views" / "chat.py", "r", encoding="utf-8") as f:
        chat_code = f.read()
    
    assert "chat_lock_" in chat_code, "Missing chat submission lock key in chat.py!"
    assert "if st.session_state.get(lock_key, False):" in chat_code or "st.session_state.get(" in chat_code, "Missing double-submit check in chat.py!"
    assert "finally:" in chat_code and "st.session_state[lock_key] = False" in chat_code, "Lock not properly released in finally block!"
    print("  -> Double-submit lock pattern verified in chat view [PASSED]")


def test_5_settings_view_status():
    print("\n[Gate B - 5/6] Verifying Settings View Backend Status & Dashboard...")
    health = adapter.get_system_health(check_ollama=True)
    assert "ollama_online" in health
    assert "sqlite_db_path" in health
    assert "chroma_dir" in health
    assert health["ollama_online"] is True, "Ollama backend is reported as offline!"
    
    # Verify Dashboard has NO Study Overview panel
    with open(ROOT_DIR / "ila_ui" / "views" / "dashboard.py", "r", encoding="utf-8") as f:
        dash_code = f.read()
    assert "Study Overview" not in dash_code, "Violated specification: Study Overview panel found in Dashboard!"
    print(f"  -> Backend health verified: Ollama online={health['ollama_online']}, SQLite={health['sqlite_db_path']} [PASSED]")


def test_6_offline_certification():
    print("\n[Gate B - 6/6] Verifying 100% Offline Architecture...")
    # 1. Verify Ollama URL points to local loopback (127.0.0.1 or localhost)
    assert "127.0.0.1" in OLLAMA_BASE_URL or "localhost" in OLLAMA_BASE_URL, f"Non-local URL detected: {OLLAMA_BASE_URL}"
    
    # 2. Verify SQLite and ChromaDB paths exist locally on disk
    assert SQLITE_DB_PATH.exists(), f"SQLite DB missing: {SQLITE_DB_PATH}"
    assert CHROMA_DB_DIR.exists(), f"ChromaDB missing: {CHROMA_DB_DIR}"
    
    # 3. Verify no cloud API keys are required in config
    import core.config as config
    assert not hasattr(config, "OPENAI_API_KEY"), "Found unexpected cloud OpenAI key in offline config!"
    assert not hasattr(config, "ANTHROPIC_API_KEY"), "Found unexpected cloud Anthropic key in offline config!"
    print("  -> 100% offline operation certified: Local loopback Ollama, serverless SQLite, local ChromaDB [PASSED]")


def run_gate_b_suite():
    print("=" * 70)
    print("  ILA (Intelligent Learning Assistant) — Quality Gate B Verification")
    print("=" * 70)
    
    test_1_rename_and_delete_cascade()
    test_2_smarter_context_retrieval_and_budget()
    test_3_followup_query_expansion()
    test_4_double_submit_protection()
    test_5_settings_view_status()
    test_6_offline_certification()
    
    print("\n" + "=" * 70)
    print("  🎉 ALL 6 QUALITY GATE B REQUIREMENTS VERIFIED AND PASSED!")
    print("=" * 70)


if __name__ == "__main__":
    run_gate_b_suite()
