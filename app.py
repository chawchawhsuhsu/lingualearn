"""LinguaLearn - intelligent English learning platform (Streamlit).

Run:  streamlit run app.py
"""
import traceback

import streamlit as st
from dotenv import load_dotenv

load_dotenv()
st.set_page_config(page_title="LinguaLearn", layout="wide")

import auth  # noqa: E402
import messaging  # noqa: E402
import seed  # noqa: E402
from config import APP_NAME  # noqa: E402
from utils import tz_label  # noqa: E402
from views import admin, common, messages, public, student, tutor  # noqa: E402
from views.common import apply_app_styles, render_sidebar_header  # noqa: E402


@st.cache_resource(show_spinner="Preparing the database (first run only)...")
def bootstrap() -> bool:
    seed.seed_if_needed()
    return True


PAGES = {
    "student": [
        ("Dashboard", student.dashboard),
        ("My profile & goals", student.profile),
        ("Diagnostic assessment", student.diagnostic),
        ("Vocabulary library", student.vocabulary),
        ("Grammar library", student.grammar),
        ("Practice quizzes", student.practice),
        ("Object practice", student.object_practice),
        ("My progress", student.progress),
        ("Find tutors", student.find_tutors),
        ("My bookings", student.bookings),
    ],
    "tutor": [
        ("Dashboard", tutor.dashboard),
        ("My tutor profile", tutor.profile),
        ("Availability", tutor.availability),
        ("Bookings & lessons", tutor.bookings),
    ],
    "admin": [
        ("Overview", admin.overview),
        ("Users", admin.users),
        ("Tutor approvals", admin.approvals),
        ("Content", admin.content),
        ("Analytics lab", admin.analytics_lab),
        ("Issue reports", admin.issues),
    ],
}
SHARED = [
    ("Inbox & AI advisor", messages.inbox_page),
    ("Help & privacy", common.help_page),
]


def main() -> None:
    apply_app_styles()
    bootstrap()
    uid = st.session_state.get("uid")
    user = auth.get_user(uid) if uid is not None else None

    if uid is not None and user is None:
        st.session_state.pop("uid", None)
        st.session_state.pop("nav", None)
        st.warning(
            f"Session reset: saved user id={uid} was not found in the database "
            "(check SQLite path or re-seed)."
        )

    if user is None or not bool(user.get("is_active", 1)):
        if user is not None and not bool(user.get("is_active", 1)):
            st.session_state.pop("uid", None)
            st.session_state.pop("nav", None)
            st.error("Your account is inactive. Please contact an administrator.")
        public.landing()
        return

    role = user.get("role")
    if role not in PAGES:
        st.error(f"Unknown role '{role}' for user id={user.get('id')}.")
        if st.button("Reset session"):
            st.session_state.clear()
            st.rerun()
        return

    pages = PAGES[role] + SHARED
    names = [n for n, _ in pages]
    if st.session_state.get("nav") not in names:
        st.session_state["nav"] = names[0]

    unread_count = messaging.unread_notification_count(int(user["id"]))

    with st.sidebar:
        render_sidebar_header(APP_NAME, user, unread_count)
        choice = st.radio("Navigate", names, key="nav")
        if st.button("Sign out", use_container_width=True):
            for k in ("uid", "nav", "auth_error", "active_conv_id"):
                st.session_state.pop(k, None)
            st.rerun()
        st.caption(f"Times shown in {tz_label()}. Model outputs are advisory.")

    try:
        dict(pages)[choice](user)
    except Exception:
        st.error(
            "Something went wrong on this page. Please try again or report the problem from Help & privacy."
        )
        with st.expander("Technical details"):
            st.code(traceback.format_exc())


main()
