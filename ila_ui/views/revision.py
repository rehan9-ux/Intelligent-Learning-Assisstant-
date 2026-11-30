"""
ILA Revision & Spaced Repetition View (Phase 5)
Interactive review portal powered by SuperMemo-2 (SM-2) algorithm and confusion remediation.
Adheres strictly to ILA — Build Workflow v4.pdf (Page 9: Adaptive explanations and revision).
"""

import streamlit as st
import ila_ui.adapter as adapter


def render_revision(student_id: str):
    st.markdown("""
        <div style="margin-bottom: 1.5rem;">
            <h1 style="font-size: 30px; font-weight: 700; color: #111827; letter-spacing: -0.025em; margin: 0;">
                🔄 Revision & Spaced Repetition
            </h1>
            <p style="font-size: 15px; color: #6b7280; margin-top: 0.3rem;">
                Scientifically scheduled review sessions using the SuperMemo-2 (SM-2) memory algorithm.
            </p>
        </div>
    """, unsafe_allow_html=True)

    rev_data = adapter.get_revision_data(student_id)
    profile = rev_data.get("profile", {})
    due_reviews = rev_data.get("due_reviews", [])
    confused_topics = rev_data.get("confused_topics", [])
    all_schedules = rev_data.get("all_schedules", [])

    tab_review, tab_confusion, tab_profile, tab_schedule = st.tabs([
        f"📅 Due for Review ({len(due_reviews)})",
        f"⚠️ Confusion Zone ({len(confused_topics)})",
        "👤 Learning Profile",
        "📈 Memory Schedule"
    ])

    # =========================================================================
    # TAB 1: DUE FOR REVIEW TODAY (SM-2 FLASHCARD QUEUE)
    # =========================================================================
    with tab_review:
        col_hdr1, col_hdr2 = st.columns([3, 2])
        with col_hdr1:
            if due_reviews:
                st.info(f"💡 You have **{len(due_reviews)} topic(s)** scheduled for spaced review today.")
            else:
                st.success("🎉 You are all caught up on scheduled reviews for today!")

        with col_hdr2:
            show_all_topics = st.checkbox(
                "📚 Show all topics (Practice anytime)",
                value=(len(due_reviews) == 0),
                key="toggle_show_all_topics",
                help="Check this to practice flashcards from ANY uploaded notes, even if not due today."
            )

        review_pool = all_schedules if show_all_topics else due_reviews

        if not review_pool:
            with st.container(border=True):
                st.markdown("""
                    <div style="text-align: center; padding: 2rem 0;">
                        <h3 style="font-size: 22px; color: #166534; font-weight: 700;">🎉 All Caught Up!</h3>
                        <p style="color: #4b5563; font-size: 15px; margin-top: 0.5rem;">
                            No topics are due for spaced repetition review today. Your memory intervals are up to date!
                        </p>
                    </div>
                """, unsafe_allow_html=True)
                if st.button("📚 Practice All Topics Anyway", key="btn_practice_anyway", type="primary"):
                    st.session_state["toggle_show_all_topics"] = True
                    st.rerun()
        else:
            topic_options = [r["topic"] for r in review_pool]

            def _format_topic_label(t_name):
                item = next((r for r in review_pool if r["topic"] == t_name), None)
                if not item:
                    return t_name
                is_due = any(d["topic"] == t_name for d in due_reviews)
                next_d = item.get("next_review_date", "Today")
                if is_due:
                    return f"🎯 {t_name} — (Due Today)"
                else:
                    return f"⏳ {t_name} — (Scheduled for {next_d})"

            selected_topic = st.selectbox(
                "Select topic to review:",
                options=topic_options,
                format_func=_format_topic_label,
                key="revision_topic_selector"
            )

            current_item = next((r for r in review_pool if r["topic"] == selected_topic), review_pool[0])
            topic_name = current_item["topic"]
            interval = current_item.get("interval", 1)
            reps = current_item.get("repetitions", 0)

            # Flashcards for this topic
            cards = adapter.get_flashcards_for_topic(topic_name)

            with st.container(border=True):
                st.markdown(f"""
                    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1.2rem;">
                        <div>
                            <h3 style="font-size: 22px; font-weight: 700; color: #111827; margin: 0;">{topic_name}</h3>
                            <p style="font-size: 13.5px; color: #6b7280; margin: 2px 0 0 0;">Active Recall Deck & Spaced Repetition</p>
                        </div>
                        <span style="background-color: #def3e8; color: #14532d; padding: 5px 14px; border-radius: 9999px; font-size: 13px; font-weight: 600;">
                            🔥 Streak: {reps} reviews · Next Interval: {interval}d
                        </span>
                    </div>
                """, unsafe_allow_html=True)

                if not cards:
                    st.info("No revision flashcards could be extracted for this topic yet. Upload relevant notes to practice.")
                else:
                    card_state_key = f"card_idx_{topic_name}"
                    flip_state_key = f"card_flip_{topic_name}"

                    if card_state_key not in st.session_state:
                        st.session_state[card_state_key] = 0
                    if flip_state_key not in st.session_state:
                        st.session_state[flip_state_key] = False

                    total_cards = len(cards)
                    curr_idx = min(st.session_state[card_state_key], total_cards - 1)
                    st.session_state[card_state_key] = curr_idx
                    card = cards[curr_idx]
                    is_flipped = st.session_state[flip_state_key]

                    # Card Deck Navigation Bar
                    nav_c1, nav_c2, nav_c3 = st.columns([1, 2, 1])
                    with nav_c1:
                        if st.button("◀ Previous", key=f"prev_card_{topic_name}", disabled=(curr_idx == 0), use_container_width=True):
                            st.session_state[card_state_key] = max(0, curr_idx - 1)
                            st.session_state[flip_state_key] = False
                            st.rerun()

                    with nav_c2:
                        st.markdown(f"""
                            <div style="text-align: center; padding: 6px 0;">
                                <span style="font-size: 14px; font-weight: 600; color: #374151;">
                                    Card {curr_idx + 1} of {total_cards}
                                </span>
                            </div>
                        """, unsafe_allow_html=True)
                        st.progress((curr_idx + 1) / total_cards)

                    with nav_c3:
                        if st.button("Next ▶", key=f"next_card_{topic_name}", disabled=(curr_idx == total_cards - 1), use_container_width=True):
                            st.session_state[card_state_key] = min(total_cards - 1, curr_idx + 1)
                            st.session_state[flip_state_key] = False
                            st.rerun()

                    st.markdown("<div style='height: 0.8rem;'></div>", unsafe_allow_html=True)

                    # --- Interactive Elevated Flashcard ---
                    if not is_flipped:
                        # FRONT OF CARD
                        st.markdown(f"""
                            <div style="
                                border: 2px solid #e5e7eb;
                                border-radius: 14px;
                                padding: 2rem 2.2rem;
                                background: linear-gradient(135deg, #ffffff 0%, #f9fafb 100%);
                                box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05);
                                min-height: 200px;
                                display: flex;
                                flex-direction: column;
                                justify-content: space-between;
                            ">
                                <div>
                                    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1rem;">
                                        <span style="background-color: #e0e7ff; color: #3730a3; padding: 3px 10px; border-radius: 6px; font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.5px;">
                                            🎯 Active Recall Prompt
                                        </span>
                                        <span style="color: #9ca3af; font-size: 13px;">
                                            Page {card['page_number']}
                                        </span>
                                    </div>
                                    <h2 style="font-size: 23px; font-weight: 700; color: #111827; margin: 0.5rem 0 1rem 0; line-height: 1.35;">
                                        {card['front']}
                                    </h2>
                                    <p style="color: #6b7280; font-size: 14.5px; line-height: 1.5;">
                                        Test your knowledge: Recall the core definitions, formulas, and key characteristics before revealing the answer.
                                    </p>
                                </div>
                            </div>
                        """, unsafe_allow_html=True)

                        st.markdown("<div style='height: 0.8rem;'></div>", unsafe_allow_html=True)

                        if st.button("👁️ Reveal Explanation & Notes (Flip Card)", key=f"flip_btn_{topic_name}_{curr_idx}", use_container_width=True, type="primary"):
                            st.session_state[flip_state_key] = True
                            st.rerun()

                    else:
                        # BACK OF CARD
                        st.markdown(f"""
                            <div style="
                                border: 2px solid #10b981;
                                border-radius: 14px;
                                padding: 1.8rem 2.2rem;
                                background: #ffffff;
                                box-shadow: 0 4px 12px -2px rgba(16, 185, 129, 0.12);
                                min-height: 200px;
                            ">
                                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.8rem;">
                                    <span style="background-color: #d1fae5; color: #065f46; padding: 3px 10px; border-radius: 6px; font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.5px;">
                                        💡 Explanation & Notes
                                    </span>
                                    <span style="color: #6b7280; font-size: 13px;">
                                        📄 {card['source_file']} (Page {card['page_number']})
                                    </span>
                                </div>
                                <h3 style="font-size: 20px; font-weight: 700; color: #111827; margin: 0.3rem 0 0.8rem 0;">
                                    {card['front']}
                                </h3>
                            </div>
                        """, unsafe_allow_html=True)

                        with st.container():
                            st.markdown(card['back'])

                        st.markdown("<div style='height: 0.6rem;'></div>", unsafe_allow_html=True)

                        if st.button("↩️ Flip Back to Question", key=f"unflip_btn_{topic_name}_{curr_idx}", use_container_width=True):
                            st.session_state[flip_state_key] = False
                            st.rerun()

                    st.markdown("<hr style='margin: 1.5rem 0 1rem 0; border: none; border-top: 1px solid #e5e7eb;'>", unsafe_allow_html=True)
                    st.markdown("<h4 style='font-size: 15px; font-weight: 700; color: #374151; margin-bottom: 0.6rem;'>Rate your recall quality (SuperMemo-2 Spaced Repetition):</h4>", unsafe_allow_html=True)

                    btn_col1, btn_col2, btn_col3 = st.columns(3)
                    with btn_col1:
                        if st.button("🔴 Hard / Missed (Reset to 1d)", key=f"rate_hard_{topic_name}_{curr_idx}", use_container_width=True):
                            res = adapter.submit_spaced_review(student_id, topic_name, quality=1)
                            st.session_state[flip_state_key] = False
                            if total_cards > 1:
                                st.session_state[card_state_key] = (curr_idx + 1) % total_cards
                            st.warning(f"Reset: '{topic_name}' scheduled for review tomorrow.")
                            st.rerun()

                    with btn_col2:
                        if st.button("🟡 Good / Recalled (Advance)", key=f"rate_good_{topic_name}_{curr_idx}", use_container_width=True):
                            res = adapter.submit_spaced_review(student_id, topic_name, quality=3)
                            st.session_state[flip_state_key] = False
                            if total_cards > 1:
                                st.session_state[card_state_key] = (curr_idx + 1) % total_cards
                            st.success(f"Recalled! Next review in **{res['new_interval_days']} days** ({res['next_review_date']}).")
                            st.rerun()

                    with btn_col3:
                        if st.button("🟢 Easy / Mastered (Expand)", key=f"rate_easy_{topic_name}_{curr_idx}", use_container_width=True):
                            res = adapter.submit_spaced_review(student_id, topic_name, quality=5)
                            st.session_state[flip_state_key] = False
                            if total_cards > 1:
                                st.session_state[card_state_key] = (curr_idx + 1) % total_cards
                            st.success(f"Mastered! Next review in **{res['new_interval_days']} days** ({res['next_review_date']}).")
                            st.rerun()

    # =========================================================================
    # TAB 2: CONFUSION ZONE & REMEDIATION
    # =========================================================================
    with tab_confusion:
        if not confused_topics:
            with st.container(border=True):
                st.markdown("""
                    <div style="text-align: center; padding: 1.5rem 0;">
                        <h4 style="font-size: 18px; color: #166534; font-weight: 700;">Zero Confusion Detected!</h4>
                        <p style="color: #6b7280; font-size: 14px; margin-top: 0.3rem;">
                            Your recent quiz accuracy is strong across all topics. If you ever struggle on consecutive questions, automated simplified breakdowns will appear here.
                        </p>
                    </div>
                """, unsafe_allow_html=True)
        else:
            st.warning("⚠️ **Active Confusion Detected:** You recently missed consecutive questions on the topics below. Use these guided breakdowns to clear up misconceptions.")

            for t in confused_topics:
                with st.container(border=True):
                    st.markdown(f"### 🎯 Remediation: **{t}**")
                    st.write("Our diagnostic engine detected learning friction on this topic. Here is a simplified breakdown starting from first principles:")

                    cards = adapter.get_flashcards_for_topic(t)
                    if cards:
                        st.markdown(f"**Key Rule:** {cards[0]['front']}")
                        st.info(cards[0]['back'])

                    col_act1, col_act2 = st.columns([1, 1])
                    with col_act1:
                        if st.button(f"💬 Ask ILA to Explain '{t}' using Analogies", key=f"chat_rem_{t}", use_container_width=True):
                            new_chat_id = adapter.create_or_reuse_chat(student_id, title=f"Help with {t}")
                            adapter.save_user_message(new_chat_id, f"Can you break down {t} for me using simple analogies? I'm having trouble understanding it.")
                            st.session_state["active_conv_id"] = new_chat_id
                            st.session_state["nav_selection"] = "My Chats"
                            st.rerun()

                    with col_act2:
                        if st.button(f"📝 Practice 2 Verification Questions", key=f"quiz_rem_{t}", use_container_width=True):
                            st.session_state["active_quiz_session"] = adapter.generate_quiz(student_id, topic=t, num_questions=2)
                            st.session_state["active_quiz_submitted"] = False
                            st.session_state["active_quiz_results"] = None
                            st.session_state["student_quiz_answers"] = {}
                            st.session_state["nav_selection"] = "My Quizzes"
                            st.rerun()

    # =========================================================================
    # TAB 3: LEARNING PROFILE & PEDAGOGY CUSTOMIZER
    # =========================================================================
    with tab_profile:
        level = profile.get("level", "beginner").capitalize()
        style = profile.get("explanation_style", "analogies")
        weak_topics = profile.get("weak_topics", [])
        mastery = profile.get("mastery", {})

        level_color = "#166534" if level == "Advanced" else "#92400e" if level == "Intermediate" else "#1e40af"
        level_bg = "#def3e8" if level == "Advanced" else "#faead6" if level == "Intermediate" else "#dbeafe"

        with st.container(border=True):
            st.markdown(f"""
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1rem;">
                    <div>
                        <h3 style="font-size: 20px; font-weight: 700; color: #111827; margin: 0;">Academic Standing</h3>
                        <p style="font-size: 13.5px; color: #6b7280; margin-top: 2px;">Inferred automatically from your quiz mastery scores.</p>
                    </div>
                    <span style="background-color: {level_bg}; color: {level_color}; padding: 6px 14px; border-radius: 9999px; font-size: 14px; font-weight: 700;">
                        {level} Level
                    </span>
                </div>
            """, unsafe_allow_html=True)

            p_col1, p_col2 = st.columns(2)
            with p_col1:
                st.markdown("**Topics Under Mastery Threshold (< 75%):**")
                if weak_topics:
                    for wt in weak_topics:
                        st.markdown(f"- 🔴 **{wt}** *(Mastery: {int(mastery.get(wt, 0.0) * 100)}%)*")
                else:
                    st.success("🎉 No weak topics! All practiced material is above 75% mastery.")

            with p_col2:
                st.markdown("**Adaptive Prompt Injection:**")
                st.caption(
                    "Before every chat response, Qwen3 receives your academic standing and weak spots, "
                    "tailoring vocabulary, complexity, and examples to your exact level."
                )

        st.markdown("<div style='height: 1rem;'></div>", unsafe_allow_html=True)

        with st.container(border=True):
            st.markdown('<h3 style="font-size: 18px; font-weight: 700; color: #111827; margin-bottom: 0.5rem;">Pedagogical Teaching Style</h3>', unsafe_allow_html=True)
            st.write("Customize how ILA structures explanations across all chats:")

            style_options = {
                "analogies": "💡 Analogies (Intuitive real-world analogies & mental models)",
                "step-by-step": "🔢 Step-by-Step (Structured, numbered logical derivations)",
                "concise": "⚡ Concise (High-yield bullet points for rapid exam review)",
                "socratic": "🤔 Socratic (Guided hints and reflective questions)"
            }

            style_keys = list(style_options.keys())
            curr_idx = style_keys.index(style) if style in style_keys else 0

            chosen_style = st.radio(
                "Select Teaching Preference:",
                options=style_keys,
                format_func=lambda x: style_options.get(x, x),
                index=curr_idx,
                label_visibility="collapsed"
            )

            if chosen_style != style:
                adapter.update_explanation_style(student_id, chosen_style)
                st.success(f"Teaching style updated to **{chosen_style.capitalize()}**! Future chat responses will adapt.")
                st.rerun()

    # =========================================================================
    # TAB 4: LONG-TERM MEMORY SCHEDULE
    # =========================================================================
    with tab_schedule:
        st.markdown('<h3 style="font-size: 18px; font-weight: 700; color: #111827; margin-bottom: 0.8rem;">SuperMemo-2 (SM-2) Review Schedule</h3>', unsafe_allow_html=True)

        if not all_schedules:
            st.info("No spaced repetition items scheduled yet. Upload notes and practice to start your schedule!")
        else:
            sched_table = []
            for s in all_schedules:
                sched_table.append({
                    "Topic": s.get("topic"),
                    "Next Review Date": s.get("next_review_date", "Today"),
                    "Interval (Days)": s.get("interval", 1),
                    "Repetitions": s.get("repetitions", 0),
                    "Ease Factor": round(s.get("ease_factor", 2.5), 2),
                    "Last Reviewed": s.get("last_reviewed_at", "")[:10] if s.get("last_reviewed_at") else "Pending"
                })
            st.dataframe(sched_table, use_container_width=True)
