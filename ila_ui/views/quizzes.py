"""
ILA Quizzes View (Phase 4)
Grounded interactive MCQ quiz interface with Bayesian Knowledge Tracing (BKT) performance tracking.
Adheres strictly to ILA — Build Workflow v4.pdf (Page 8: Quiz generation + performance tracking).
"""

import streamlit as st
import ila_ui.adapter as adapter


def render_quizzes(student_id: str):
    st.markdown("""
        <div style="margin-bottom: 1.5rem;">
            <h1 style="font-size: 30px; font-weight: 700; color: #111827; letter-spacing: -0.025em; margin: 0;">
                📝 My Quizzes & Knowledge Tracing
            </h1>
            <p style="font-size: 15px; color: #6b7280; margin-top: 0.3rem;">
                Practice with grounded questions from your course notes. Track your mastery over time with adaptive AI.
            </p>
        </div>
    """, unsafe_allow_html=True)

    tab_take, tab_mastery = st.tabs(["🎯 Take a Quiz", "📊 Performance & Topic Mastery"])

    # =========================================================================
    # TAB 1: TAKE A QUIZ
    # =========================================================================
    with tab_take:
        # Check if an active quiz session is stored in session state
        active_quiz = st.session_state.get("active_quiz_session")
        quiz_submitted = st.session_state.get("active_quiz_submitted", False)
        quiz_results_summary = st.session_state.get("active_quiz_results")

        if not active_quiz:
            # Quiz Setup Form
            with st.container(border=True):
                st.markdown('<h3 style="font-size: 18px; font-weight: 700; color: #111827; margin: 0 0 1rem 0;">Configure Practice Session</h3>', unsafe_allow_html=True)

                col_mode, col_num = st.columns([2, 1])
                with col_mode:
                    quiz_mode = st.radio(
                        "Practice Mode",
                        options=["🎯 Adaptive Practice (Focus on Weak Topics)", "📚 Specific Course Topic"],
                        index=0,
                        help="Adaptive mode uses Bayesian Knowledge Tracing to target concepts you need to practice most."
                    )

                with col_num:
                    num_q = st.selectbox("Number of Questions", options=[3, 4, 5], index=1)

                selected_topic = None
                if "Specific Course Topic" in quiz_mode:
                    available_topics = adapter.get_quiz_topics()
                    selected_topic = st.selectbox(
                        "Select Topic from your Uploaded Notes:",
                        options=available_topics if available_topics else ["General Course Review"]
                    )

                st.markdown("<div style='height: 0.5rem;'></div>", unsafe_allow_html=True)
                if st.button("🚀 Start Quiz", type="primary", use_container_width=True):
                    is_adaptive = "Adaptive" in quiz_mode
                    with st.spinner("Analyzing course notes and generating grounded questions..."):
                        quiz_data = adapter.generate_quiz(
                            student_id=student_id,
                            topic=selected_topic,
                            num_questions=num_q,
                            adaptive=is_adaptive
                        )

                    if not quiz_data.get("questions"):
                        st.error("⚠️ Could not generate quiz questions from indexed notes. Please ensure notes are uploaded in 'My Notes'.")
                    else:
                        st.session_state["active_quiz_session"] = quiz_data
                        st.session_state["active_quiz_submitted"] = False
                        st.session_state["active_quiz_results"] = None
                        st.rerun()

        else:
            # Active Quiz Interface
            questions = active_quiz.get("questions", [])
            mode = active_quiz.get("mode")
            plan_reasons = active_quiz.get("plan_reasons", [])

            # Banner showing adaptive rationale
            if mode == "adaptive" and plan_reasons:
                with st.container(border=True):
                    st.markdown("**🎯 Adaptive Study Plan:**")
                    for r in plan_reasons:
                        st.markdown(f"- {r}")

            st.markdown(f"<h3 style='font-size: 19px; font-weight: 700; color: #111827; margin: 1rem 0;'>Questions (Total: {len(questions)})</h3>", unsafe_allow_html=True)

            # Store student answers in state
            if "student_quiz_answers" not in st.session_state:
                st.session_state["student_quiz_answers"] = {}

            # Render questions
            for idx, q in enumerate(questions):
                qid = q.get("id", f"q_{idx+1}")
                q_text = q.get("question", "")
                options = q.get("options", [])
                topic = q.get("topic", "General")
                source_file = q.get("source_file", "Notes")
                page_num = q.get("page_number", 1)

                with st.container(border=True):
                    st.markdown(f"""
                        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.5rem;">
                            <span style="font-weight: 700; font-size: 16px; color: #111827;">Question {idx + 1}</span>
                            <span style="font-size: 12px; font-weight: 600; background: #e2efe9; color: #0f5132; padding: 2px 8px; border-radius: 9999px;">{topic}</span>
                        </div>
                        <div style="font-size: 15px; color: #1f2937; margin-bottom: 1rem; line-height: 1.4;">
                            {q_text}
                        </div>
                    """, unsafe_allow_html=True)

                    if not quiz_submitted:
                        # Radio input for student selection
                        chosen = st.radio(
                            f"Select an answer for Q{idx+1}:",
                            options=options,
                            index=None,
                            key=f"user_choice_{qid}",
                            label_visibility="collapsed"
                        )
                        if chosen:
                            st.session_state["student_quiz_answers"][qid] = chosen
                    else:
                        # Review mode after submission
                        user_ans = st.session_state["student_quiz_answers"].get(qid, "No answer selected")
                        correct_ans = q.get("answer", "")
                        explanation = q.get("explanation", "")
                        is_correct = (user_ans.strip() == correct_ans.strip())

                        if is_correct:
                            st.success(f"✅ **Your Answer:** {user_ans} *(Correct!)*")
                        else:
                            st.error(f"❌ **Your Answer:** {user_ans}")
                            st.info(f"💡 **Correct Answer:** {correct_ans}")

                        if explanation:
                            st.markdown(f"**Explanation:** {explanation}")
                        st.caption(f"📖 *Verified from: {source_file} (Page {page_num})*")

            # Bottom Actions
            if not quiz_submitted:
                st.markdown("<div style='height: 1rem;'></div>", unsafe_allow_html=True)
                col_sub1, col_sub2 = st.columns([3, 1])
                with col_sub1:
                    if st.button("Submit Quiz Answers", type="primary", use_container_width=True):
                        # Compile answers
                        submission_payload = []
                        for q in questions:
                            qid = q.get("id")
                            user_ans = st.session_state["student_quiz_answers"].get(qid, "")
                            submission_payload.append({
                                "question": q.get("question"),
                                "topic": q.get("topic", "General"),
                                "options": q.get("options", []),
                                "selected_option": user_ans,
                                "correct_answer": q.get("answer"),
                                "explanation": q.get("explanation", "")
                            })

                        # Submit through adapter
                        res = adapter.submit_quiz_answers(student_id=student_id, results=submission_payload)
                        st.session_state["active_quiz_submitted"] = True
                        st.session_state["active_quiz_results"] = res
                        st.rerun()

                with col_sub2:
                    if st.button("Cancel", type="secondary", use_container_width=True):
                        st.session_state["active_quiz_session"] = None
                        st.session_state["active_quiz_submitted"] = False
                        st.session_state["active_quiz_answers"] = {}
                        st.rerun()

            else:
                # Results Banner
                score = quiz_results_summary.get("score_percentage", 0.0)
                corr = quiz_results_summary.get("correct", 0)
                tot = quiz_results_summary.get("total", 0)

                st.markdown("<div style='height: 1rem;'></div>", unsafe_allow_html=True)
                with st.container(border=True):
                    st.markdown(f"""
                        <div style="text-align: center; padding: 1rem 0;">
                            <h2 style="font-size: 26px; font-weight: 800; color: #111827; margin: 0;">
                                Quiz Completed!
                            </h2>
                            <p style="font-size: 18px; font-weight: 600; color: {'#166534' if score >= 75 else '#92400e' if score >= 50 else '#991b1b'}; margin-top: 0.4rem;">
                                Score: {corr} / {tot} ({score}%)
                            </p>
                            <p style="font-size: 14px; color: #6b7280;">
                                Bayesian Knowledge Tracing scores have been updated in your profile.
                            </p>
                        </div>
                    """, unsafe_allow_html=True)

                if st.button("Take Another Quiz", type="primary", use_container_width=True):
                    st.session_state["active_quiz_session"] = None
                    st.session_state["active_quiz_submitted"] = False
                    st.session_state["active_quiz_results"] = None
                    st.session_state["student_quiz_answers"] = {}
                    st.rerun()

    # =========================================================================
    # TAB 2: PERFORMANCE & TOPIC MASTERY (BKT)
    # =========================================================================
    with tab_mastery:
        st.markdown('<h3 style="font-size: 20px; font-weight: 700; color: #111827; margin: 0.5rem 0 1rem 0;">Topic Mastery (Bayesian Knowledge Tracing)</h3>', unsafe_allow_html=True)

        mastery_report = adapter.get_student_mastery(student_id)

        if not mastery_report:
            st.info("ℹ️ No quiz data recorded yet. Complete your first practice quiz above to generate BKT knowledge tracing scores!")
        else:
            # Overview metric columns
            total_quizzed = sum(m["total_attempts"] for m in mastery_report.values())
            mastered_count = sum(1 for m in mastery_report.values() if m["status"] == "Mastered")
            in_prog_count = sum(1 for m in mastery_report.values() if m["status"] == "In Progress")
            needs_work_count = sum(1 for m in mastery_report.values() if m["status"] == "Needs Practice")

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Total Answers", total_quizzed)
            c2.metric("🟢 Mastered Topics", mastered_count)
            c3.metric("🟡 In Progress", in_prog_count)
            c4.metric("🔴 Needs Review", needs_work_count)

            st.markdown("<hr style='margin: 1.5rem 0; border: none; border-top: 1px solid #f3f4f6;'>", unsafe_allow_html=True)

            # Topic Cards Grid
            t_col1, t_col2 = st.columns(2, gap="medium")
            topics_list = list(mastery_report.values())

            for i, item in enumerate(topics_list):
                target_col = t_col1 if i % 2 == 0 else t_col2
                with target_col:
                    with st.container(border=True):
                        topic_name = item["topic"]
                        status = item["status"]
                        b_color = item["badge_color"]
                        t_color = item["text_color"]
                        score = item["mastery_score"]
                        acc = item["accuracy"]
                        attempts = item["total_attempts"]
                        used_bkt = item["used_bkt"]

                        st.markdown(f"""
                            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.6rem;">
                                <h4 style="font-size: 16px; font-weight: 700; color: #111827; margin: 0;">{topic_name}</h4>
                                <span style="background-color: {b_color}; color: {t_color}; padding: 3px 10px; border-radius: 9999px; font-size: 12px; font-weight: 600;">
                                    {status}
                                </span>
                            </div>
                            <div style="margin-bottom: 0.8rem;">
                                <div style="display: flex; justify-content: space-between; font-size: 13px; color: #6b7280; margin-bottom: 4px;">
                                    <span>Mastery Level</span>
                                    <span style="font-weight: 700; color: #111827;">{int(score * 100)}%</span>
                                </div>
                                <div style="width: 100%; background: #e5e7eb; border-radius: 9999px; height: 8px;">
                                    <div style="width: {min(100, int(score * 100))}%; background: {'#0c5b44' if score >= 0.75 else '#d97706' if score >= 0.50 else '#dc2626'}; height: 8px; border-radius: 9999px;"></div>
                                </div>
                            </div>
                            <div style="display: flex; justify-content: space-between; font-size: 12.5px; color: #6b7280;">
                                <span>Attempts: <b>{attempts}</b></span>
                                <span>Accuracy: <b>{int(acc * 100)}%</b></span>
                                <span>Model: <b>{'BKT' if used_bkt else 'Direct %'}</b></span>
                            </div>
                        """, unsafe_allow_html=True)

            # Historical Log
            st.markdown("<hr style='margin: 1.5rem 0; border: none; border-top: 1px solid #f3f4f6;'>", unsafe_allow_html=True)
            st.markdown('<h4 style="font-size: 17px; font-weight: 700; color: #111827; margin-bottom: 0.8rem;">Recent Quiz Attempts</h4>', unsafe_allow_html=True)

            history = adapter.get_student_quiz_history(student_id)
            if history:
                table_rows = []
                for h in reversed(history[-15:]):
                    table_rows.append({
                        "Timestamp": h.get("timestamp", "")[:19].replace("T", " "),
                        "Topic": h.get("topic", ""),
                        "Question": h.get("question", "")[:50] + "...",
                        "Your Answer": h.get("selected_option", ""),
                        "Result": "✅ Correct" if h.get("is_correct") else "❌ Incorrect"
                    })
                st.dataframe(table_rows, use_container_width=True)
