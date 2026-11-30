"""
ILA — Intelligent Learning Assistant
Streamlit Main Application Shell (Phase 3C-a)
Features:
- Local Student ID profile session management (SHA-256 derived)
- Sidebar navigation: Dashboard, My Chats, My Notes, My Quizzes (P4), Revision (P5), Settings, Logout
- Unified integration boundary through ila_ui/adapter.py (zero direct RAG imports)
- 100% Offline execution
"""

import streamlit as st
import ila_ui.adapter as adapter
from ila_ui.styles import apply_theme
from ila_ui.views.dashboard import render_dashboard
from ila_ui.views.chat import render_chat
from ila_ui.views.notes import render_notes
from ila_ui.views.quizzes import render_quizzes
from ila_ui.views.revision import render_revision
from ila_ui.views.settings import render_settings


# 1. Page Configuration & Custom Theme
st.set_page_config(
    page_title="ILA — Offline AI Study Assistant",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Apply stitch_ila_offline_study_dashboard design system
apply_theme()


def login_screen():
    """Displays local student session login screen if no active profile."""
    st.markdown("<br><br>", unsafe_allow_html=True)
    col1, col2, col3 = st.columns([1, 2, 1])

    with col2:
        with st.container(border=True):
            st.title("🎓 Intelligent Learning Assistant")
            st.subheader("Your 100% Offline AI Academic Tutor")
            st.write("Grounding explanations in your course materials with step-by-step problem solving and adaptive learning.")

            st.markdown("---")

            name = st.text_input("Enter your name to start or resume your session:", value="Student", placeholder="e.g. Alex, Rehan...")

            if st.button("Enter Learning Portal", type="primary", use_container_width=True):
                clean_name = name.strip() if name.strip() else "Student"
                student_id = adapter.get_student_id(clean_name)
                st.session_state["student_id"] = student_id
                st.session_state["student_name"] = clean_name
                st.session_state["nav_selection"] = "Dashboard"
                st.rerun()


def main():
    # Enforce Student Session
    if "student_id" not in st.session_state or not st.session_state["student_id"]:
        login_screen()
        return

    student_id = st.session_state["student_id"]
    student_name = st.session_state.get("student_name", "Student")

    # 2. Sidebar Navigation Shell (Matches code.html lines 59-101)
    with st.sidebar:
        st.markdown(f"""
            <div style="padding: 0.5rem 0.2rem 1.2rem 0.2rem;">
                <h1 style="font-size: 28px; font-weight: 800; color: #111827; letter-spacing: -0.03em; margin: 0;">ILA</h1>
                <div style="font-size: 13px; color: #9ca3af; margin-top: 3px;">
                    👤 {student_name} <span style="font-family: monospace; font-size: 11px; background: #e5e7eb; padding: 1px 5px; border-radius: 4px;">{student_id}</span>
                </div>
            </div>
        """, unsafe_allow_html=True)

        nav_options = [
            "Dashboard",
            "My Chats",
            "My Notes",
            "My Quizzes (P4)",
            "Revision (P5)",
            "Settings"
        ]

        # 1. Normalize nav_selection state
        curr_nav = st.session_state.get("nav_selection", "Dashboard")
        if curr_nav not in nav_options:
            if "Quiz" in curr_nav:
                curr_nav = "My Quizzes (P4)"
            elif "Revision" in curr_nav:
                curr_nav = "Revision (P5)"
            else:
                curr_nav = "Dashboard"
            st.session_state["nav_selection"] = curr_nav

        # 2. Synchronize separate widget state BEFORE radio is instantiated
        st.session_state["sidebar_nav_widget"] = curr_nav

        def _handle_radio_change():
            st.session_state["nav_selection"] = st.session_state["sidebar_nav_widget"]

        st.radio(
            "Navigate",
            nav_options,
            key="sidebar_nav_widget",
            on_change=_handle_radio_change
        )
        nav_choice = st.session_state["nav_selection"]

        st.markdown("---")

        # Quick New Chat Action in Sidebar
        if st.button("➕ New Chat", use_container_width=True):
            new_id = adapter.create_or_reuse_chat(student_id, title="New Conversation")
            st.session_state["active_conv_id"] = new_id
            st.session_state["nav_selection"] = "My Chats"
            st.rerun()

        st.markdown("<br><br>", unsafe_allow_html=True)
        # Logout Action
        if st.button("🚪 Logout", use_container_width=True, type="secondary"):
            st.session_state.clear()
            st.rerun()

    # 3. View Routing
    if nav_choice == "Dashboard":
        render_dashboard(student_id=student_id, student_name=student_name)
    elif nav_choice == "My Chats":
        render_chat(student_id=student_id)
    elif nav_choice == "My Notes":
        render_notes(student_id=student_id)
    elif nav_choice == "My Quizzes (P4)":
        render_quizzes(student_id=student_id)
    elif nav_choice == "Revision (P5)":
        render_revision(student_id=student_id)
    elif nav_choice == "Settings":
        render_settings(student_id=student_id, student_name=student_name)


if __name__ == "__main__":
    main()
