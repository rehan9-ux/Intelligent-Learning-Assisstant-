"""
ILA Chat View (Phase 3C-a)
Multi-conversation interface with streaming RAG responses, routing badges,
source citations, empty-chat reuse, and category/topic database logging.
"""

import streamlit as st
import ila_ui.adapter as adapter


def render_chat(student_id: str):
    conversations = adapter.get_student_conversations(student_id)

    # 1. Active Conversation Resolution
    active_id = st.session_state.get("active_conv_id")
    if not active_id or not any(c["id"] == active_id for c in conversations):
        if conversations:
            active_id = conversations[0]["id"]
        else:
            # Create first conversation
            active_id = adapter.create_or_reuse_chat(student_id, title="New Conversation")
        st.session_state["active_conv_id"] = active_id

    # 2. Conversation Header & Switcher Layout
    header_col1, header_col2 = st.columns([3, 2])

    with header_col1:
        current_conv = adapter.get_conversation_details(active_id, student_id)
        current_title = current_conv.get("title", "New Conversation") if current_conv else "New Conversation"
        st.subheader(f"💬 {current_title}")

    with header_col2:
        act_col1, act_col2, act_col3 = st.columns([1, 1, 1.2])

        # Rename Chat
        with act_col1:
            with st.popover("✏️ Rename", use_container_width=True):
                new_title_input = st.text_input("New Title", value=current_title, max_chars=40, key=f"rename_input_{active_id}")
                if st.button("Save", key=f"save_title_{active_id}", use_container_width=True, type="primary"):
                    if new_title_input.strip():
                        adapter.rename_conversation(active_id, new_title_input.strip())
                        st.rerun()

        # Delete Chat
        with act_col2:
            with st.popover("🗑️ Delete", use_container_width=True):
                st.write("Delete this chat and its messages?")
                if st.button("Confirm Delete", key=f"confirm_del_{active_id}", use_container_width=True, type="primary"):
                    adapter.remove_conversation(active_id, student_id)
                    st.session_state["active_conv_id"] = None
                    st.rerun()

        # New Chat
        with act_col3:
            if st.button("➕ New Chat", use_container_width=True, type="secondary"):
                new_id = adapter.create_or_reuse_chat(student_id, title="New Conversation")
                st.session_state["active_conv_id"] = new_id
                st.rerun()

    # Conversation Selector Dropdown if multiple conversations exist
    if len(conversations) > 1:
        conv_options = {c["id"]: f"{c.get('title', 'Untitled')} ({c.get('message_count', 0)} msgs)" for c in conversations}
        selected_id = st.selectbox(
            "Select Conversation",
            options=list(conv_options.keys()),
            format_func=lambda x: conv_options.get(x, x),
            index=list(conv_options.keys()).index(active_id) if active_id in conv_options else 0,
            label_visibility="collapsed"
        )
        if selected_id != active_id:
            st.session_state["active_conv_id"] = selected_id
            st.rerun()

    # 2.5 Target Document Filter Selector (Ask from specific PDF)
    available_docs = adapter.get_available_documents()
    all_notes_label = "📚 All Uploaded Notes (Search Everywhere)"
    doc_options = [all_notes_label] + available_docs

    filter_key = f"chat_doc_filter_{active_id}"
    current_filter = st.session_state.get(filter_key, all_notes_label)
    if current_filter not in doc_options:
        current_filter = all_notes_label

    doc_col1, doc_col2 = st.columns([3, 1])
    with doc_col1:
        selected_doc = st.selectbox(
            "Select Target Study Material / PDF:",
            options=doc_options,
            index=doc_options.index(current_filter),
            key=f"select_doc_{active_id}",
            help="Choose a specific PDF if you want questions to be answered strictly from that file."
        )
        st.session_state[filter_key] = selected_doc

    with doc_col2:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        if selected_doc != all_notes_label:
            st.caption(f"🔒 Target: **{selected_doc}**")
        else:
            st.caption("🌐 Target: **All Uploaded Notes**")

    active_source_filter = None if selected_doc == all_notes_label else selected_doc

    st.markdown("---")

    # 3. Render Historical Messages for the Active Conversation (Context Isolation)
    messages = adapter.get_chat_messages(active_id)

    for msg in messages:
        role = msg.get("role")
        content = msg.get("content", "")
        category = msg.get("category")
        topic = msg.get("topic")

        with st.chat_message(role):
            if role == "assistant" and category:
                st.caption(f"🏷️ **Routed Category:** `{category}` | **Topic:** `{topic or 'general'}`")
            st.markdown(content)

    # 4. Chat Input & Live Streaming Execution with Double-Submit Protection
    lock_key = f"chat_lock_{active_id}"
    user_query = st.chat_input("Ask a question about your study materials...")

    if user_query:
        if st.session_state.get(lock_key, False):
            # Double-submit prevented: query already being processed
            return
        st.session_state[lock_key] = True

        try:
            # Check if conversation needs title update (if title is still 'New Conversation')
            if not messages or (current_conv and current_conv.get("title") == "New Conversation"):
                adapter.set_chat_title_from_question(active_id, user_query)

            # A. Display & Save User Message
            with st.chat_message("user"):
                st.markdown(user_query)
            adapter.save_user_message(active_id, user_query)

            # B. Stream Assistant Response
            with st.chat_message("assistant"):
                meta_placeholder = st.empty()
                response_placeholder = st.empty()
                citation_placeholder = st.empty()

                full_response = ""
                routed_category = None
                detected_topic = None
                sources = []

                # Execute streaming router with conv_id for smart context & follow-up expansion
                for event in adapter.ask_question_stream(
                    user_query,
                    student_id=student_id,
                    source_filter=active_source_filter,
                    conv_id=active_id
                ):
                    e_type = event.get("type")

                    if e_type == "metadata":
                        routed_category = event.get("category")
                        classification = event.get("classification", {})
                        detected_topic = classification.get("target_concept") or "general"
                        filter_badge = f" | 📄 **PDF:** `{active_source_filter}`" if active_source_filter else ""
                        meta_placeholder.caption(f"🏷️ **Routed Category:** `{routed_category}` | **Topic:** `{detected_topic}`{filter_badge}")

                    elif e_type == "token":
                        full_response += event.get("token", "")
                        response_placeholder.markdown(full_response + "▌")

                    elif e_type == "sources":
                        sources = event.get("sources", [])

                # Finalize output display
                response_placeholder.markdown(full_response)

                # Display citations if any
                if sources:
                    with citation_placeholder.expander(f"📚 Verified Sources ({len(sources)} cited)", expanded=False):
                        for s in sources:
                            fname = s.get("source_file", "Notes")
                            pnum = s.get("page_number", "N/A")
                            sim = s.get("similarity_score", 0.0)
                            snippet = s.get("snippet", "")
                            st.markdown(f"**{fname}** — Page {pnum} *(Relevance: {sim * 100:.1f}%)*")
                            if snippet:
                                st.caption(f"> {snippet}")

                # C. Save Assistant Message in SQLite with Category and Topic Metadata
                adapter.save_assistant_message(
                    conv_id=active_id,
                    content=full_response,
                    category=routed_category,
                    topic=detected_topic
                )
        except Exception as e:
            err_msg = str(e)
            if "10061" in err_msg or "Connection refused" in err_msg or "Failed to establish a new connection" in err_msg:
                st.error(
                    "⚠️ **Ollama Offline:** Unable to connect to local Ollama server at `http://localhost:11434`. "
                    "Please ensure `ollama serve` is running in your terminal."
                )
            else:
                st.error(f"⚠️ **Error processing question:** {err_msg}")
            return
        finally:
            st.session_state[lock_key] = False

        # Rerun to cleanly sync state
        st.rerun()
