"""Landing, login and registration."""
import streamlit as st

import auth
from config import APP_NAME
from views.common import privacy_text


def landing():
    st.title(APP_NAME)
    st.subheader("An intelligent English learning and personalised tutoring platform")
    c1, c2, c3 = st.columns(3)
    c1.markdown(
        "**Learn**\n\nVocabulary and grammar activities (A1-B1), a diagnostic assessment and a clear "
        "progress history."
    )
    c2.markdown(
        "**See & say**\n\nPoint a camera or upload a photo of an everyday object and practise its English "
        "word."
    )
    c3.markdown(
        "**Connect**\n\nFind tutors ranked by your goals, level and learning gaps - with the reasons "
        "shown."
    )
    st.caption("Model outputs (groups, outlooks, tutor matches) are advisory and may be wrong.")

    tab_in, tab_up = st.tabs(["Sign in", "Create account"])

    with tab_in:
        err = st.session_state.pop("auth_error", None)
        if err:
            st.error(err)

        with st.form("login_form"):
            email = st.text_input("Email", key="login_email")
            pw = st.text_input("Password", type="password", key="login_password")
            go = st.form_submit_button("Sign in", type="primary")

        if go:
            user, msg = auth.login(email, pw)
            if user and user.get("id") is not None:
                st.session_state["uid"] = int(user["id"])
                st.session_state.pop("nav", None)
                st.rerun()
            else:
                st.session_state["auth_error"] = msg or "Sign-in failed."
                st.rerun()

    with tab_up:
        with st.form("register_form"):
            name = st.text_input("Full name", key="reg_name")
            email = st.text_input("Email address", key="reg_email")
            role = st.radio("I am a", ["student", "tutor"], horizontal=True, key="reg_role")
            pw = st.text_input(
                "Password (min 8 characters, letters and a digit)",
                type="password",
                key="reg_password",
            )
            ok_terms = st.checkbox(
                "I have read the privacy information below and agree to my data being used as described.",
                key="reg_terms",
            )
            go = st.form_submit_button("Create account", type="primary")

        with st.expander("Privacy information"):
            privacy_text()

        if go:
            if not ok_terms:
                st.warning("Please accept the privacy information to continue.")
            else:
                ok, msg = auth.register(email, name, pw, role)
                if ok:
                    st.success(msg)
                else:
                    st.error(msg)
