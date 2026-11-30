"""
ILA Settings & Diagnostics View (Phase 3C-a)
Displays student identity, backend storage paths, offline model status, and profile reset controls.
"""

import streamlit as st
import ila_ui.adapter as adapter


def render_settings(student_id: str, student_name: str):
    st.title("⚙️ System Settings & Diagnostics")
    st.caption("Inspect local runtime status, storage locations, and student session settings.")

    st.markdown("---")

    # 1. Student Identity Information
    st.subheader("👤 Student Profile")
    with st.container(border=True):
        col1, col2 = st.columns(2)
        with col1:
            st.text_input("Student Name", value=student_name, disabled=True)
        with col2:
            st.text_input("Local Session ID (SHA-256)", value=student_id, disabled=True)
        st.caption("All chats, notes, and quiz histories are cryptographically partitioned using this local session ID.")

    st.markdown("---")

    # 2. Local Backend Diagnostics
    st.subheader("🖥️ Offline Engine & Storage Diagnostics")
    health = adapter.get_system_health()

    with st.container(border=True):
        col_m1, col_m2 = st.columns(2)
        with col_m1:
            st.markdown(f"**Ollama Local API:** `{health.get('ollama_url')}`")
            st.markdown(f"**Reasoning LLM:** `{health.get('llm_model')}`")
            st.markdown(f"**Embedding Model:** `{health.get('embed_model')}`")
        with col_m2:
            st.markdown(f"**Unified SQLite DB:** `{health.get('sqlite_db_path')}`")
            st.markdown(f"**ChromaDB Vector Store:** `{health.get('chroma_dir')}`")
            st.markdown(f"**Indexed Knowledge:** `{health.get('total_documents')} documents / {health.get('total_chunks')} chunks`")

    st.markdown("---")

    # 3. Data Reset & Privacy
    st.subheader("🗑️ Reset Local Profile")
    st.warning("Resetting your profile will delete your conversation history and quiz results for this student ID. Vector notes remain available.")

    if st.button("Reset Profile Data", type="secondary"):
        adapter.clear_student_data(student_id)
        st.success("Profile data reset successfully.")
        st.session_state["active_conv_id"] = None
        st.rerun()
