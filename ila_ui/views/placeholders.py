"""
ILA Phase 4 & 5 Placeholders (Phase 3C-a)
Clean placeholder views displaying upcoming features without premature learning logic,
strictly adhering to the Phase 3C-a specification.
"""

import streamlit as st


def render_quizzes_placeholder():
    st.title("🎯 My Quizzes (Phase 4)")
    st.caption("Adaptive Multiple-Choice Quizzes & Bayesian Knowledge Tracing")

    st.markdown("---")

    with st.container(border=True):
        st.subheader("🚀 Coming in Phase 4")
        st.markdown("""
        **What to expect in the next phase:**
        * **Automated MCQ Generation:** Grounded quiz questions dynamically generated from your uploaded notes.
        * **Bayesian Knowledge Tracing (pyBKT):** Machine learning models estimating your topic-by-topic mastery from right/wrong answer sequences.
        * **Adaptive Topic Targeting:** Quizzes that prioritize your weak topics (< 75% mastery) for targeted review.
        """)
        st.info("💡 **Phase 3C-a Foundation Complete:** The `quiz_results` database schema and student session keys are already prepared to seamlessly connect to the Phase 4 engine.")


def render_revision_placeholder():
    st.title("🔄 Revision & Memory (Phase 5)")
    st.caption("Personalized Explanations & Spaced Repetition Scheduling")

    st.markdown("---")

    with st.container(border=True):
        st.subheader("🚀 Coming in Phase 5")
        st.markdown("""
        **What to expect in Phase 5:**
        * **SuperMemo-2 (SM-2) Spaced Repetition:** Calculates optimal review intervals so you review concepts right before forgetting them.
        * **Dynamic Student Profile Injection:** Adapts Qwen3's explanation depth (analogies vs. mathematical formalisms) to your current knowledge level.
        * **Confusion Detection:** Automatically simplifies explanations with real-world examples when repeated difficulties occur on a topic.
        """)
        st.info("💡 **Phase 3C-a Foundation Complete:** Every conversation turn is already logging routing categories and topic tags to power Phase 5's confusion detection.")
