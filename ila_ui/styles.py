"""
ILA Custom Design System & CSS
Matches stitch_ila_offline_study_dashboard/code.html design specifications:
- Background: #f8faf9
- Sidebar: #fcfcfc with rounded pill navigation
- Brand Green: #0c5b44
- Cards: border-radius 16px, subtle shadows, clean typography
- 100% High Contrast: Enforces crisp dark text (#111827) preventing white-on-white text
"""

THEME_CSS = """
<style>
/* Global Reset & Base System Font (Zero Network Overhead) */
html, body, [class*="css"], [data-testid="stAppViewContainer"], .stApp {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Inter", Helvetica, Arial, sans-serif !important;
    background-color: #f8faf9 !important;
    color: #111827 !important;
}

/* Force dark crisp headings and paragraphs globally */
h1, h2, h3, h4, h5, h6 {
    color: #111827 !important;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Inter", Helvetica, Arial, sans-serif !important;
    letter-spacing: -0.02em !important;
}

p, span, div, label {
    color: #111827;
}

/* Main Content Area Spacing */
.main .block-container {
    padding-top: 2.5rem !important;
    padding-bottom: 3rem !important;
    max-width: 1200px !important;
}

/* Sidebar Customization */
[data-testid="stSidebar"] {
    background-color: #fcfcfc !important;
    border-right: 1px solid #f0f2f1 !important;
    padding-top: 1.5rem !important;
}

[data-testid="stSidebar"] * {
    color: #111827;
}

/* Sidebar Nav Header Label */
[data-testid="stSidebar"] [data-testid="stWidgetLabel"] label,
[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p {
    font-size: 12px !important;
    font-weight: 700 !important;
    text-transform: uppercase !important;
    letter-spacing: 0.07em !important;
    color: #6b7280 !important;
    margin-bottom: 0.5rem !important;
}

/* Sidebar Radio Group */
[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] {
    gap: 0.35rem !important;
}

/* Completely remove the default radio circle/bullet icon */
[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] > label > div:first-child {
    display: none !important;
}

[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] > label input[type="radio"] {
    display: none !important;
}

/* Sidebar Navigation Pill */
[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] > label {
    display: flex !important;
    align-items: center !important;
    border-radius: 12px !important;
    padding: 0.6rem 0.95rem !important;
    margin: 0 !important;
    background-color: transparent !important;
    border: 1px solid transparent !important;
    cursor: pointer !important;
    transition: all 0.15s ease-in-out !important;
    width: 100% !important;
}

[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] > label:hover {
    background-color: #f3f4f6 !important;
}

[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] > label div,
[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] > label p {
    font-size: 14.5px !important;
    font-weight: 500 !important;
    color: #374151 !important;
    margin: 0 !important;
}

[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] > label:hover div,
[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] > label:hover p {
    color: #111827 !important;
}

/* Active Navigation Pill (Matches code.html lines 22-23: bg #e2efe9, text #0f5132) */
[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] > label:has(input:checked),
[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] > label[data-checked="true"] {
    background-color: #e2efe9 !important;
}

[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] > label:has(input:checked) div,
[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] > label:has(input:checked) p,
[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] > label[data-checked="true"] div,
[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] > label[data-checked="true"] p {
    color: #0f5132 !important;
    font-weight: 600 !important;
}

/* Streamlit Container / Cards styling */
div[data-testid="stVerticalBlock"] > div:has(> div[data-testid="stContainer"]),
div[data-testid="stContainer"] {
    background-color: #ffffff !important;
    border: 1px solid #e5e7eb !important;
    border-radius: 16px !important;
    box-shadow: 0 2px 12px rgba(0, 0, 0, 0.03) !important;
    padding: 1.4rem !important;
}

/* Badges */
.badge-indexed {
    display: inline-flex;
    align-items: center;
    padding: 0.25rem 0.75rem;
    border-radius: 9999px;
    font-size: 12px;
    font-weight: 600;
    background-color: #def3e8;
    color: #14532d;
}

.badge-indexing {
    display: inline-flex;
    align-items: center;
    padding: 0.25rem 0.75rem;
    border-radius: 9999px;
    font-size: 12px;
    font-weight: 600;
    background-color: #faead6;
    color: #92400e;
}

/* Primary Button (Brand Green #0c5b44) */
button[data-testid="baseButton-primary"],
button[kind="primary"] {
    background-color: #0c5b44 !important;
    color: #ffffff !important;
    border: none !important;
    border-radius: 14px !important;
    font-weight: 600 !important;
    font-size: 15px !important;
    padding: 0.75rem 1.4rem !important;
    transition: all 0.15s ease-in-out !important;
}

button[data-testid="baseButton-primary"]:hover,
button[kind="primary"]:hover {
    background-color: #0a523d !important;
    box-shadow: 0 4px 14px rgba(12, 91, 68, 0.22) !important;
}

button[data-testid="baseButton-primary"] *,
button[kind="primary"] * {
    color: #ffffff !important;
    font-weight: 600 !important;
}

/* Secondary Button (Clean white button with gray border) */
button[data-testid="baseButton-secondary"],
button[kind="secondary"] {
    background-color: #ffffff !important;
    border: 1px solid #d1d5db !important;
    border-radius: 12px !important;
    font-weight: 500 !important;
    font-size: 14px !important;
    color: #374151 !important;
    transition: all 0.15s ease-in-out !important;
}

button[data-testid="baseButton-secondary"]:hover,
button[kind="secondary"]:hover {
    background-color: #f9fafb !important;
    border-color: #9ca3af !important;
    color: #111827 !important;
}

button[data-testid="baseButton-secondary"] *,
button[kind="secondary"] * {
    color: #374151 !important;
    font-weight: 500 !important;
}

button[data-testid="baseButton-secondary"]:hover *,
button[kind="secondary"]:hover * {
    color: #111827 !important;
}
</style>
"""


def apply_theme():
    """Injects the exact stitch_ila_offline_study_dashboard design system into Streamlit."""
    import streamlit as st
    st.markdown(THEME_CSS, unsafe_allow_html=True)
