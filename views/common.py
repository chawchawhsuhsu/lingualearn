"""Shared UI helpers: theme CSS, sidebar header, quiz renderer, navigation callbacks, help/privacy page."""
import streamlit as st

import db
from utils import now_iso


def apply_app_styles() -> None:
    """Apply LinguaLearn's shared SaaS stylesheet across all pages."""
    st.markdown(
        """
        <style>
        :root {
            --ll-bg: #F4F6FA;
            --ll-surface: #FFFFFF;
            --ll-border: #E2E8F0;
            --ll-text: #0F172A;
            --ll-muted: #64748B;
            --ll-primary: #1D4ED8;
            --ll-primary-soft: #EFF6FF;
            --ll-accent: #EAB308;
        }

        /* Tighter above-the-fold layout */
        .block-container {
            padding-top: 1.4rem;
            padding-bottom: 2rem;
            max-width: 1280px;
        }

        /* Clean page header + short yellow accent bar */
        .ll-page-header {
            margin-bottom: 1rem;
            padding-bottom: 0.65rem;
            border-bottom: 1px solid var(--ll-border);
        }
        .ll-page-title {
            font-size: 1.65rem;
            font-weight: 700;
            color: var(--ll-text);
            margin: 0;
            line-height: 1.2;
        }
        .ll-accent-bar {
            width: 56px;
            height: 3px;
            background: var(--ll-accent);
            border-radius: 999px;
            margin-top: 0.45rem;
        }

        /* Sidebar brand & compact profile card */
        section[data-testid="stSidebar"] {
            background-color: #FFFFFF;
            border-right: 1px solid var(--ll-border);
        }
        .ll-brand {
            font-size: 1.3rem;
            font-weight: 800;
            color: var(--ll-text);
            letter-spacing: -0.02em;
            margin-bottom: 0.25rem;
        }
        .ll-profile-card {
            display: flex;
            align-items: center;
            gap: 0.7rem;
            padding: 0.7rem 0.8rem;
            border: 1px solid var(--ll-border);
            border-radius: 12px;
            background: var(--ll-bg);
            margin: 0.6rem 0 0.75rem 0;
        }
        .ll-avatar {
            width: 38px;
            height: 38px;
            border-radius: 999px;
            background: var(--ll-primary);
            color: #FFFFFF;
            font-weight: 700;
            display: flex;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
        }
        .ll-user-name {
            font-weight: 700;
            font-size: 0.92rem;
            color: var(--ll-text);
            line-height: 1.2;
        }
        .ll-role-pill {
            display: inline-block;
            font-size: 0.72rem;
            font-weight: 600;
            color: var(--ll-primary);
            background: var(--ll-primary-soft);
            padding: 0.1rem 0.45rem;
            border-radius: 999px;
            margin-top: 0.2rem;
            text-transform: uppercase;
        }
        .ll-unread-pill {
            display: inline-block;
            font-size: 0.76rem;
            color: var(--ll-muted);
            background: #F1F5F9;
            border: 1px solid var(--ll-border);
            padding: 0.22rem 0.6rem;
            border-radius: 999px;
            margin-bottom: 0.75rem;
        }

        /* Turn sidebar radio items into SaaS navigation rows */
        section[data-testid="stSidebar"] div[role="radiogroup"] {
            gap: 0.15rem;
        }
        section[data-testid="stSidebar"] div[role="radiogroup"] label > div:first-child {
            display: none;
        }
        section[data-testid="stSidebar"] div[role="radiogroup"] label {
            width: 100%;
            padding: 0.5rem 0.75rem;
            border-radius: 8px;
            border-left: 3px solid transparent;
            color: #334155;
            font-size: 0.9rem;
            font-weight: 500;
            transition: background-color 0.15s ease, color 0.15s ease;
        }
        section[data-testid="stSidebar"] div[role="radiogroup"] label:hover {
            background-color: var(--ll-primary-soft);
            color: var(--ll-primary);
        }
        section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) {
            background-color: var(--ll-primary-soft);
            border-left-color: var(--ll-accent);
            color: var(--ll-primary);
            font-weight: 700;
        }

        /* Soften bordered cards across all views */
        div[data-testid="stVerticalBlockBorderWrapper"] {
            background-color: var(--ll-surface);
            border: 1px solid var(--ll-border);
            border-radius: 12px;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
        }

        /* Inbox & card badges */
        .ll-badge {
            font-size: 0.68rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            padding: 0.14rem 0.45rem;
            border-radius: 999px;
            background: #F1F5F9;
            color: #334155;
            border: 1px solid var(--ll-border);
        }
        .ll-chat-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding-bottom: 0.55rem;
            margin-bottom: 0.55rem;
            border-bottom: 1px solid var(--ll-border);
        }
        .ll-chat-title {
            font-size: 1.05rem;
            font-weight: 700;
            color: var(--ll-text);
            margin: 0;
        }
        .ll-empty-state {
            text-align: center;
            padding: 2.2rem 1rem;
            color: var(--ll-muted);
            font-size: 0.9rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_sidebar_header(app_name: str, user: dict, unread_count: int) -> None:
    """Render sidebar branding, compact user profile card, and unread notification pill."""
    name = str(user.get("name") or "User")
    role = str(user.get("role") or "member")
    initial = name[:1].upper() or "U"

    st.markdown(
        f"""
        <div class="ll-brand">{app_name}</div>
        <div class="ll-accent-bar"></div>
        <div class="ll-profile-card">
            <div class="ll-avatar">{initial}</div>
            <div>
                <div class="ll-user-name">{name}</div>
                <div class="ll-role-pill">{role}</div>
            </div>
        </div>
        <div class="ll-unread-pill">{unread_count} unread notification(s)</div>
        """,
        unsafe_allow_html=True,
    )


def page_header(title: str, subtitle: str | None = None) -> None:
    """Render a consistent page header with the yellow accent underline."""
    sub_html = f'<div style="color:#64748B;font-size:0.9rem;margin-top:0.35rem;">{subtitle}</div>' if subtitle else ""
    st.markdown(
        f"""
        <div class="ll-page-header">
            <div class="ll-page-title">{title}</div>
            <div class="ll-accent-bar"></div>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def goto(page: str) -> None:
    """Callback-safe navigation (runs before the next rerun, so it may set the radio's key)."""
    st.session_state["nav"] = page


def open_activity(activity_id: int, page: str = "Practice quizzes") -> None:
    st.session_state["practice_activity"] = activity_id
    st.session_state["practice_kind"] = "All"
    st.session_state["practice_level"] = "All"
    st.session_state["nav"] = page


def esc(text: str) -> str:
    """Escape markdown-significant underscores used for blanks."""
    return text.replace("_", "\\_")


def quiz(questions: list, key: str, submit_label: str = "Submit answers"):
    """Render a quiz form. Returns (submitted, responses, all_answered). Answer keys are never shown."""
    with st.container(border=True):
        with st.form(key):
            responses = {}
            for i, q in enumerate(questions, 1):
                st.markdown(f"**{i}. {esc(q['text'])}**")
                if q["qtype"] == "mcq":
                    responses[q["id"]] = st.radio(
                        "Choose one answer",
                        q["options"],
                        index=None,
                        key=f"{key}_q{q['id']}",
                        label_visibility="collapsed",
                    )
                else:
                    responses[q["id"]] = st.text_input(
                        "Type your answer",
                        key=f"{key}_q{q['id']}",
                        label_visibility="collapsed",
                        placeholder="Type your answer",
                    )
            submitted = st.form_submit_button(submit_label, type="primary")
    answered = all((v or "").strip() for v in responses.values())
    return submitted, responses, answered


def show_results(details: list, score: int, max_score: int) -> None:
    pct = score / max_score if max_score else 0
    with st.container(border=True):
        st.progress(pct, text=f"Score: {score}/{max_score} ({pct:.0%})")
        for i, d in enumerate(details, 1):
            status = "CORRECT" if d["correct"] else "INCORRECT"
            st.markdown(f"**{i}. {esc(d['text'])}** · `{status}`")
            if d["correct"]:
                st.caption(f"Your answer: {d['response']}. {d['explanation']}")
            else:
                st.caption(
                    f"Your answer: {d['response'] or '(blank)'} · Correct answer: **{d['answer']}**. {d['explanation']}"
                )


def quiz_flow(key: str, parent_type: str, parent_id: int, student_id: int, save_fn, learning, after=None):
    """Full quiz life-cycle: form -> grade -> save -> show feedback -> retry."""
    res_key, start_key, nonce_key = f"{key}_result", f"{key}_started", f"{key}_nonce"
    nonce = st.session_state.setdefault(nonce_key, 0)
    if res_key in st.session_state:
        details, score, max_score = st.session_state[res_key]
        show_results(details, score, max_score)
        if after:
            after(details, score, max_score)
        if st.button("Try again", key=f"{key}_retry"):
            for k in (res_key, start_key):
                st.session_state.pop(k, None)
            st.session_state[nonce_key] = nonce + 1
            st.rerun()
        return
    questions = learning.get_questions(parent_type, parent_id)
    if not questions:
        st.info("No questions have been added yet.")
        return
    st.session_state.setdefault(start_key, now_iso())
    submitted, responses, answered = quiz(questions, f"{key}_{nonce}")
    if submitted:
        if not answered:
            st.warning("Please answer every question before submitting.")
            return
        details, score, max_score = learning.grade(parent_type, parent_id, responses)
        save_fn(student_id, parent_id, st.session_state[start_key], details, score, max_score)
        st.session_state[res_key] = (details, score, max_score)
        st.rerun()


def privacy_text():
    st.markdown(
        "- We collect only what the learning features need: your account, profile, quiz/diagnostic results, "
        "tutor bookings and object-recognition **metadata** (class, confidence, time).\n"
        "- **Camera and uploaded images are processed in memory and are not saved.** Only the recognised word and "
        "confidence are logged.\n"
        "- Analytics use pseudonymous keys instead of names or emails. Group labels and progress outlooks are "
        "**advisory and may be wrong**; they are not grades and not a judgement about you.\n"
        "- We never infer emotion, intelligence, motivation or attention from faces or appearance.\n"
        "- Tutors only see learning information for students they have a confirmed or completed lesson with."
    )


def help_page(user):
    page_header("Help & privacy", "Data protection practices, privacy details, and issue reporting.")
    with st.container(border=True):
        st.subheader("How your data is used")
        privacy_text()
    st.write("")
    with st.container(border=True):
        st.subheader("Report a problem")
        with st.form("issue_form", clear_on_submit=True):
            cat = st.selectbox(
                "Category",
                ["Content error", "Tutor profile", "Bug", "Privacy concern", "Other"],
            )
            desc = st.text_area("Describe the issue", max_chars=1000)
            if st.form_submit_button("Send report", type="primary"):
                if len(desc.strip()) < 10:
                    st.warning("Please add a little more detail.")
                else:
                    db.execute(
                        "INSERT INTO issue_reports(reporter_id,category,description,created_at) VALUES(?,?,?,?)",
                        (user["id"], cat, desc.strip(), now_iso()),
                    )
                    st.success("Thank you - an administrator will review your report.")
