"""
ILA Notes View (Phase 3C-a)
PDF notes management: upload with status tracking (Pending -> Indexing -> Indexed),
SHA-256 deduplication, chunk count summaries, and vector memory inspection.
"""

import streamlit as st
import ila_ui.adapter as adapter


def render_notes(student_id: str):
    st.title("📚 Study Notes & Memory")
    st.caption("Upload lecture slides, textbook PDFs, or study sheets. All files are indexed 100% offline.")

    st.markdown("---")

    # 1. Upload Section
    st.subheader("📤 Upload New Notes (PDF)")
    uploaded_file = st.file_uploader(
        "Choose a PDF file to index into vector memory",
        type=["pdf"],
        help="Select a PDF containing text, slides, or chapters."
    )

    if uploaded_file is not None:
        file_bytes = uploaded_file.getvalue()
        file_name = uploaded_file.name

        col_btn, col_info = st.columns([1, 3])
        with col_btn:
            process_btn = st.button("Index Document", type="primary", use_container_width=True)

        if process_btn:
            status_box = st.status(f"Processing '{file_name}'...", expanded=True)
            progress_bar = status_box.progress(10, text="Reading file & computing SHA-256 hash...")

            def progress_callback(current: int, total: int, msg: str):
                pct = int((current / total) * 100) if total > 0 else 0
                progress_bar.progress(min(pct, 100), text=msg)

            # Ingest via adapter
            res = adapter.ingest_pdf_file(
                file_bytes=file_bytes,
                file_name=file_name,
                progress_callback=progress_callback
            )

            status = res.get("status")
            if status == "already_indexed":
                status_box.update(label="Document Already Indexed", state="complete", expanded=False)
                st.info(f"ℹ️ **{file_name}** is already indexed in vector memory ({res.get('chunk_count', 0)} chunks). Deduplication skipped re-embedding.")
            elif status == "success":
                status_box.update(label="Indexing Complete!", state="complete", expanded=False)
                st.success(f"✅ Successfully indexed **{file_name}** into **{res.get('chunk_count', 0)} chunks**!")
                st.rerun()
            else:
                status_box.update(label="Indexing Failed", state="error", expanded=True)
                st.error(f"❌ {res.get('message', 'Failed to index document.')}")

    st.markdown("---")

    # 2. Indexed Documents Table
    st.subheader("📑 Currently Indexed Documents")
    notes = adapter.get_indexed_notes()

    if not notes:
        st.warning("No study materials uploaded yet. Upload your first PDF above!")
    else:
        # Display as structured metrics & table
        total_chunks = sum(n.get("chunk_count", 0) for n in notes)
        m_col1, m_col2 = st.columns(2)
        m_col1.metric("Total Documents", len(notes))
        m_col2.metric("Total Vector Chunks", total_chunks)

        table_data = []
        for n in notes:
            table_data.append({
                "Document Name": n.get("file_name", "Unknown"),
                "Vector Chunks": n.get("chunk_count", 0),
                "Indexed At": n.get("indexed_at", "")[:19].replace("T", " "),
                "Content Hash (SHA-256)": n.get("file_hash", "")[:16] + "..."
            })

        st.dataframe(table_data, use_container_width=True)
