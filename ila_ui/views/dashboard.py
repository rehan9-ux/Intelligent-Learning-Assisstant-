"""
ILA Dashboard View
Implements the exact design from stitch_ila_offline_study_dashboard/code.html:
- Header: 'Welcome back, {name}' + 'Pick up where you left off, or start something new.'
- Action Banner: Brand Green (#0c5b44) 'New Chat' CTA card with plus icon
- Grid: Left 'Recent Chats' card (with View all), Right 'Study Materials' card (with Manage & Upload notes)
"""

import streamlit as st
from datetime import datetime
import ila_ui.adapter as adapter


def _format_time_ago(iso_timestamp: str) -> str:
    """Formats ISO timestamp to human-friendly relative time (e.g. '2 hours ago', 'Yesterday')."""
    if not iso_timestamp:
        return "Recently"
    try:
        dt = datetime.fromisoformat(iso_timestamp)
        now = datetime.now()
        diff = now - dt

        seconds = diff.total_seconds()
        if seconds < 120:
            return "Just now"
        elif seconds < 3600:
            return f"{int(seconds // 60)} minutes ago"
        elif seconds < 86400:
            hours = int(seconds // 3600)
            return "1 hour ago" if hours == 1 else f"{hours} hours ago"
        elif seconds < 172800:
            return "Yesterday"
        else:
            days = int(seconds // 86400)
            return "Last week" if days > 7 else f"{days} days ago"
    except Exception:
        return iso_timestamp[:10]


def render_dashboard(student_id: str, student_name: str):
    # 1. Header Section: Greeting (Matches code.html lines 107-110)
    st.markdown(f"""
        <div style="margin-bottom: 1.8rem;">
            <h1 style="font-size: 32px; font-weight: 700; color: #111827; letter-spacing: -0.025em; line-height: 1.2; margin: 0;">
                Welcome back, {student_name}
            </h1>
            <p style="font-size: 15.5px; color: #6b7280; margin-top: 0.4rem; font-weight: 400; margin-bottom: 0;">
                Pick up where you left off, or start something new.
            </p>
        </div>
    """, unsafe_allow_html=True)

    # 2. Action Banner: New Chat CTA (Matches code.html lines 112-125)
    # Single unified prominent green CTA button without duplicate stacked elements
    if st.button("➕   New Chat   —   Ask a question about your notes", type="primary", use_container_width=True):
        conv_id = adapter.create_or_reuse_chat(student_id, title="New Conversation")
        st.session_state["active_conv_id"] = conv_id
        st.session_state["nav_selection"] = "My Chats"
        st.rerun()

    st.markdown("<div style='height: 1.2rem;'></div>", unsafe_allow_html=True)

    # 3. Two-Column Cards Grid (Matches code.html lines 126-228)
    col_left, col_right = st.columns(2, gap="large")

    # --- LEFT COLUMN: Recent Chats Card ---
    with col_left:
        with st.container(border=True):
            # Card Header
            h_col1, h_col2 = st.columns([3, 1])
            with h_col1:
                st.markdown('<h3 style="font-size: 18px; font-weight: 700; color: #111827; margin: 0; padding-top: 4px; letter-spacing: -0.015em;">Recent Chats</h3>', unsafe_allow_html=True)
            with h_col2:
                if st.button("View all", key="btn_view_all_chats", type="secondary", use_container_width=True):
                    st.session_state["nav_selection"] = "My Chats"
                    st.rerun()

            st.markdown("<hr style='margin: 0.75rem 0 0.5rem 0; border: none; border-top: 1px solid #f3f4f6;'>", unsafe_allow_html=True)

            # Chat List Items
            conversations = adapter.get_student_conversations(student_id)
            if not conversations:
                st.markdown("""
                    <div style="padding: 2.5rem 0; text-align: center; color: #9ca3af; font-size: 14px;">
                        No conversations yet. Click <b>New Chat</b> above to begin!
                    </div>
                """, unsafe_allow_html=True)
            else:
                for conv in conversations[:5]:
                    c_id = conv.get("id")
                    c_title = conv.get("title") or "Untitled Conversation"
                    c_msgs = conv.get("message_count", 0)
                    time_ago = _format_time_ago(conv.get("updated_at"))

                    # Individual Chat Row (Matches code.html lines 138-176)
                    row_col1, row_col2 = st.columns([4, 1])
                    with row_col1:
                        st.markdown(f"""
                            <div style="padding: 0.5rem 0;">
                                <div style="font-size: 14.5px; font-weight: 600; color: #111827; line-height: 1.3;">
                                    {c_title}
                                </div>
                                <div style="font-size: 13px; color: #9ca3af; margin-top: 2px;">
                                    {time_ago} · {c_msgs} messages
                                </div>
                            </div>
                        """, unsafe_allow_html=True)
                    with row_col2:
                        if st.button("Open", key=f"open_chat_{c_id}", type="secondary", use_container_width=True):
                            st.session_state["active_conv_id"] = c_id
                            st.session_state["nav_selection"] = "My Chats"
                            st.rerun()

                    st.markdown("<hr style='margin: 0; border: none; border-top: 1px solid #f3f4f6;'>", unsafe_allow_html=True)

    # --- RIGHT COLUMN: Study Materials Card ---
    with col_right:
        with st.container(border=True):
            # Card Header
            m_col1, m_col2 = st.columns([3, 1])
            with m_col1:
                st.markdown('<h3 style="font-size: 18px; font-weight: 700; color: #111827; margin: 0; padding-top: 4px; letter-spacing: -0.015em;">Study Materials</h3>', unsafe_allow_html=True)
            with m_col2:
                if st.button("Manage", key="btn_manage_notes", type="secondary", use_container_width=True):
                    st.session_state["nav_selection"] = "My Notes"
                    st.rerun()

            st.markdown("<hr style='margin: 0.75rem 0 0.5rem 0; border: none; border-top: 1px solid #f3f4f6;'>", unsafe_allow_html=True)

            # Notes List Items (Matches code.html lines 188-219)
            notes = adapter.get_indexed_notes()
            if not notes:
                st.markdown("""
                    <div style="padding: 2.5rem 0; text-align: center; color: #9ca3af; font-size: 14px;">
                        No study materials uploaded yet. Click <b>Upload notes</b> below!
                    </div>
                """, unsafe_allow_html=True)
            else:
                for note in notes[:5]:
                    fname = note.get("file_name", "Document.pdf")
                    chunks = note.get("chunk_count", 0)

                    nrow_col1, nrow_col2 = st.columns([3, 1])
                    with nrow_col1:
                        st.markdown(f"""
                            <div style="padding: 0.5rem 0;">
                                <div style="font-size: 14.5px; font-weight: 600; color: #111827; line-height: 1.3;">
                                    {fname}
                                </div>
                                <div style="font-size: 13px; color: #9ca3af; margin-top: 2px;">
                                    {chunks} chunks
                                </div>
                            </div>
                        """, unsafe_allow_html=True)
                    with nrow_col2:
                        st.markdown("""
                            <div style="padding-top: 0.6rem; text-align: right;">
                                <span class="badge-indexed">Indexed</span>
                            </div>
                        """, unsafe_allow_html=True)

                    st.markdown("<hr style='margin: 0; border: none; border-top: 1px solid #f3f4f6;'>", unsafe_allow_html=True)

            st.markdown('<div style="height: 1.2rem;"></div>', unsafe_allow_html=True)

            # Bottom Action: Upload notes (Matches code.html lines 222-226)
            if st.button("Upload notes", key="btn_upload_notes_bottom", type="secondary", use_container_width=True):
                st.session_state["nav_selection"] = "My Notes"
                st.rerun()
