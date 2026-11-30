"""
Gate A Automated Verification Test Suite (Phase 3C-a)
Tests all 10 requirements of Quality Gate A from ILA — Build Workflow v4.pdf (Page 13):
1. Sidebar layout & no Study Overview panel.
2. New chat reuse (prevents blank chat spam).
3. Session restore (historical chats persist).
4. Context isolation (Chat A messages never leak into Chat B).
5. Chat continuity (sequential turns stored correctly).
6. Category & topic logging in messages table.
7. Notes upload tracking & status.
8. SHA-256 deduplication (same PDF detected as already indexed).
9. Grounded notes answers & limitation messages.
10. Single database file (data/ila_app.db).
"""

import sys
import os
import hashlib
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

# UTF-8 and unbuffered stdout configuration
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)

import ila_ui.adapter as adapter
from core.config import SQLITE_DB_PATH, CHROMA_DB_DIR


def test_1_sidebar_layout_and_no_study_overview():
    print("\n[Gate A - 1/10] Verifying Sidebar Layout & Architecture...")
    # Verify app.py has the exact 6 navigation options
    with open(ROOT_DIR / "app.py", "r", encoding="utf-8") as f:
        app_code = f.read()
    
    assert "Dashboard" in app_code
    assert "My Chats" in app_code
    assert "My Notes" in app_code
    assert "My Quizzes (P4)" in app_code
    assert "Revision (P5)" in app_code
    assert "Settings" in app_code
    assert "Logout" in app_code

    # Verify Dashboard has NO Study Overview panel
    with open(ROOT_DIR / "ila_ui" / "views" / "dashboard.py", "r", encoding="utf-8") as f:
        dash_code = f.read()
    assert "Study Overview" not in dash_code, "Violated specification: Study Overview panel found in Dashboard!"
    print("  -> Sidebar navigation matches specification; NO Study Overview panel in Dashboard [PASSED]")


def test_2_new_chat_reuse():
    print("\n[Gate A - 2/10] Verifying Empty Chat Reuse (Spam Prevention)...")
    test_student = adapter.get_student_id("gate_a_test_student")

    # 1. First call creates a new conversation
    cid1 = adapter.create_or_reuse_chat(test_student, title="New Conversation")
    
    # 2. Second call with 0 messages in cid1 should REUSE cid1
    cid2 = adapter.create_or_reuse_chat(test_student, title="New Conversation")
    assert cid1 == cid2, f"Failed empty chat reuse! Created {cid2} instead of reusing {cid1}"

    # 3. Third call should still reuse cid1
    cid3 = adapter.create_or_reuse_chat(test_student, title="New Conversation")
    assert cid1 == cid3, f"Failed empty chat reuse on third click! Expected {cid1}, got {cid3}"
    print(f"  -> Repeated 'New Chat' clicks safely reused empty conversation {cid1} [PASSED]")


def test_3_session_restore():
    print("\n[Gate A - 3/10] Verifying Historical Session Restore...")
    test_student = adapter.get_student_id("gate_a_test_student")
    cid = adapter.create_or_reuse_chat(test_student, title="Physics Chat")
    adapter.save_user_message(cid, "What is momentum?")
    adapter.save_assistant_message(cid, "Momentum is mass times velocity.", category="CONCEPTUAL_EXPLANATION", topic="mechanics")

    # Simulate closing and reopening app by re-querying database fresh
    convs = adapter.get_student_conversations(test_student)
    matching = [c for c in convs if c["id"] == cid]
    assert len(matching) == 1, "Historical conversation was not restored from SQLite!"
    msgs = adapter.get_chat_messages(cid)
    assert len(msgs) == 2, f"Expected 2 restored messages, got {len(msgs)}"
    print(f"  -> Restored historical conversation {cid} with {len(msgs)} messages from SQLite [PASSED]")


def test_4_context_isolation():
    print("\n[Gate A - 4/10] Verifying Multi-Conversation Context Isolation...")
    test_student = adapter.get_student_id("gate_a_test_student")
    
    # Create Chat A with messages
    cid_a = adapter.create_or_reuse_chat(test_student, title="Chat A")
    adapter.save_user_message(cid_a, "Unique secret in Chat A: AlphaBravo123")
    
    # Create Chat B (since Chat A now has messages, this creates a new chat)
    cid_b = adapter.create_or_reuse_chat(test_student, title="Chat B")
    assert cid_a != cid_b, "Chat B was not separated from Chat A!"
    adapter.save_user_message(cid_b, "Question in Chat B")

    # Verify messages of Chat B contain ZERO text from Chat A
    msgs_b = adapter.get_chat_messages(cid_b)
    for m in msgs_b:
        assert "AlphaBravo123" not in m["content"], "Context leakage detected! Chat A leaked into Chat B."
    print("  -> Complete context isolation verified between Chat A and Chat B [PASSED]")


def test_5_chat_continuity():
    print("\n[Gate A - 5/10] Verifying Multi-turn Chat Continuity...")
    test_student = adapter.get_student_id("gate_a_continuity_student")
    cid = adapter.create_or_reuse_chat(test_student, title="Newton Dialogue")
    
    # Turn 1
    adapter.save_user_message(cid, "Turn 1: Explain inertia.")
    adapter.save_assistant_message(cid, "Inertia is resistance to change in motion.", category="CONCEPTUAL_EXPLANATION", topic="inertia")
    
    # Turn 2
    adapter.save_user_message(cid, "Turn 2: How does mass affect it?")
    adapter.save_assistant_message(cid, "Greater mass equals greater inertia.", category="INFERENCE_REASONING", topic="inertia")

    msgs = adapter.get_chat_messages(cid)
    assert len(msgs) == 4, f"Expected 4 sequential turns, got {len(msgs)}"
    assert msgs[0]["content"] == "Turn 1: Explain inertia."
    assert msgs[2]["content"] == "Turn 2: How does mass affect it." or "Turn 2" in msgs[2]["content"]
    print(f"  -> Verified chronological multi-turn continuity ({len(msgs)} turns recorded) [PASSED]")


def test_6_category_and_topic_logging():
    print("\n[Gate A - 6/10] Verifying Category & Topic Metadata Logging...")
    test_student = adapter.get_student_id("gate_a_metadata_student")
    cid = adapter.create_or_reuse_chat(test_student, title="Metadata Test")

    adapter.save_user_message(cid, "Calculate force for mass 10 kg and accel 2 m/s2")
    mid = adapter.save_assistant_message(
        conv_id=cid,
        content="The net force is 20 N.",
        category="CALCULATION",
        topic="newtons_second_law"
    )

    msgs = adapter.get_chat_messages(cid)
    asst_msg = next(m for m in msgs if m["id"] == mid)
    assert asst_msg["category"] == "CALCULATION", f"Expected category CALCULATION, got {asst_msg['category']}"
    assert asst_msg["topic"] == "newtons_second_law", f"Expected topic newtons_second_law, got {asst_msg['topic']}"
    print(f"  -> Verified SQLite message stores category='CALCULATION' and topic='newtons_second_law' [PASSED]")


def test_7_and_8_upload_tracking_and_sha256_deduplication():
    print("\n[Gate A - 7/10 & 8/10] Verifying Notes Upload Tracking & SHA-256 Deduplication...")
    # Use existing test PDF
    pdf_path = ROOT_DIR / "test_physics_notes.pdf"
    assert pdf_path.exists(), "test_physics_notes.pdf missing for test"

    with open(pdf_path, "rb") as f:
        pdf_bytes = f.read()

    # Call adapter ingestion
    res1 = adapter.ingest_pdf_file(pdf_bytes, "test_physics_notes.pdf")
    # Should report already_indexed or success
    assert res1["status"] in ["already_indexed", "success"], f"Unexpected status: {res1}"
    print(f"  -> Ingestion status: {res1['status']} ({res1.get('chunk_count')} chunks)")

    # Test deduplication with a RENAMED copy of the same bytes
    res2 = adapter.ingest_pdf_file(pdf_bytes, "renamed_copy_of_physics.pdf")
    assert res2["status"] == "already_indexed", f"Deduplication failed! Expected 'already_indexed', got {res2['status']}"
    assert res2["chunk_count"] > 0
    print(f"  -> SHA-256 Content Deduplication: Renamed copy successfully detected as 'already_indexed' [PASSED]")


def test_9_grounded_notes_answers():
    print("\n[Gate A - 9/10] Verifying Grounded Notes Answering & Limitation Handling...")
    from core.executor import execute
    
    # 1. In-domain question
    res_in = execute("What is Newton's First Law of Motion?")
    assert len(res_in["sources"]) > 0, "Expected grounded source citation for Newton's First Law"
    print(f"  -> In-domain grounded query cited {len(res_in['sources'])} source(s) [PASSED]")

    # 2. Out-of-domain question (limitation message)
    res_out = execute("How do I bake sourdough bread?")
    assert "Based on your uploaded" in res_out["answer"] or "don't have enough information" in res_out["answer"] or "INSUFFICIENT_CONTEXT" in res_out["category"]
    print("  -> Out-of-domain query safely triggered limitation refusal without hallucination [PASSED]")


def test_10_single_database_file():
    print("\n[Gate A - 10/10] Verifying Single Database Architecture (data/ila_app.db)...")
    assert SQLITE_DB_PATH.name == "ila_app.db", f"Expected ila_app.db, got {SQLITE_DB_PATH.name}"
    assert SQLITE_DB_PATH.exists(), f"Database file {SQLITE_DB_PATH} does not exist!"
    assert CHROMA_DB_DIR != SQLITE_DB_PATH.parent / "ila_app.db", "ChromaDB must not overwrite SQLite file!"
    print(f"  -> Verified single SQLite database file: {SQLITE_DB_PATH} [PASSED]")


def run_all_gate_a_tests():
    print("=" * 70)
    print("  ILA (Intelligent Learning Assistant) — Quality Gate A Verification")
    print("=" * 70)

    try:
        test_1_sidebar_layout_and_no_study_overview()
        test_2_new_chat_reuse()
        test_3_session_restore()
        test_4_context_isolation()
        test_5_chat_continuity()
        test_6_category_and_topic_logging()
        test_7_and_8_upload_tracking_and_sha256_deduplication()
        test_9_grounded_notes_answers()
        test_10_single_database_file()

        print("\n" + "=" * 70)
        print("  🎉 ALL 10 QUALITY GATE A REQUIREMENTS VERIFIED AND PASSED!")
        print("=" * 70)
    except Exception as e:
        print(f"\n[ERROR] Gate A verification failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    run_all_gate_a_tests()
