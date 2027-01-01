"""Tutor pages: dashboard, profile & specialisations, availability, bookings & lesson notes."""
from datetime import datetime, time, timedelta

import streamlit as st

import db
import learning
import tutoring
from config import CEFR_LEVELS, GOALS, TEACHING_MODES
from utils import fmt_local, now_iso, now_utc, split_csv, to_local, tz_label
from views.common import goto


def _profile_row(uid):
    return db.fetch_one("SELECT * FROM tutor_profiles WHERE user_id=?", (uid,)) or {}


def dashboard(user):
    uid = user["id"]
    st.title(f"Tutor dashboard - {user['name']}")
    p = _profile_row(uid)
    status = p.get("approval_status", "pending")
    if status == "approved":
        st.success("Your profile is approved and visible to students.")
    elif status == "pending":
        st.warning("Your profile is awaiting administrator approval. Complete your profile and availability meanwhile.")
    else:
        st.error(f"Your profile was rejected. {p.get('decision_note', '')} Please update it and contact an administrator.")
    rows = tutoring.bookings_for(uid, "tutor")
    now = now_iso()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Pending requests", sum(b["status"] == "requested" for b in rows))
    c2.metric("Upcoming confirmed", sum(b["status"] == "confirmed" and b["start_at"] >= now for b in rows))
    c3.metric("Completed lessons", sum(b["status"] == "completed" for b in rows))
    c4.metric("Open slots", db.fetch_one("SELECT COUNT(*) n FROM availability_slots WHERE tutor_id=? AND status='open' "
                                         "AND start_at>=?", (uid, now))["n"])
    rev = db.fetch_one("SELECT AVG(rating) a, COUNT(*) n FROM reviews WHERE tutor_id=?", (uid,))
    if rev and rev["n"]:
        st.write(f"⭐ Average rating **{rev['a']:.1f}** from {rev['n']} review(s)")
    if any(b["status"] == "requested" for b in rows):
        st.button("Review booking requests", on_click=goto, args=("Bookings & lessons",), type="primary")


def profile(user):
    uid = user["id"]
    st.title("My tutor profile")
    p = _profile_row(uid)
    with st.form("tutor_profile"):
        bio = st.text_area("Teaching description", p.get("bio", ""), max_chars=600)
        exp = st.text_area("Experience summary", p.get("experience", ""), max_chars=400)
        c1, c2 = st.columns(2)
        rate = c1.number_input("Hourly rate ($)", 0.0, 500.0, float(p.get("hourly_rate", 0) or 0), step=1.0)
        mode_now = p.get("teaching_mode", "Online")
        mode = c2.selectbox("Teaching mode", TEACHING_MODES, index=TEACHING_MODES.index(mode_now) if mode_now in TEACHING_MODES else 0)
        if st.form_submit_button("Save profile", type="primary"):
            if len(bio.strip()) < 20:
                st.warning("Please write a short teaching description (at least 20 characters).")
            else:
                db.execute("UPDATE tutor_profiles SET bio=?, experience=?, hourly_rate=?, teaching_mode=? WHERE user_id=?",
                           (bio.strip(), exp.strip(), rate, mode, uid))
                st.success("Profile saved." + ("" if p.get("approval_status") == "approved" else " It will be reviewed by an administrator."))
    st.subheader("Specialisations")
    specs = db.fetch_all("SELECT * FROM tutor_specializations WHERE tutor_id=? ORDER BY id", (uid,))
    for s in specs:
        c1, c2 = st.columns([5, 1])
        c1.write(f"**{s['skill']}** · levels {s['bands'].replace(',', ', ')} · {s['description']}")
        if c2.button("Remove", key=f"rs_{s['id']}"):
            db.execute("DELETE FROM tutor_specializations WHERE id=? AND tutor_id=?", (s["id"], uid))
            st.rerun()
    with st.form("add_spec", clear_on_submit=True):
        skill = st.selectbox("Skill / topic", GOALS)
        bands = st.multiselect("Levels you teach", CEFR_LEVELS, default=CEFR_LEVELS[:1])
        desc = st.text_input("Short description", max_chars=120)
        if st.form_submit_button("Add specialisation"):
            if not bands:
                st.warning("Choose at least one level.")
            elif any(s["skill"] == skill for s in specs):
                st.warning("You already listed this skill - remove it first to change levels.")
            else:
                db.execute("INSERT INTO tutor_specializations(tutor_id,skill,bands,description) VALUES(?,?,?,?)",
                           (uid, skill, ",".join(bands), desc.strip()))
                st.rerun()


def availability(user):
    uid = user["id"]
    st.title("My availability")
    st.caption(f"All times are shown in {tz_label()}. Slots must start at least 1 hour from now and cannot overlap.")
    with st.form("add_slot"):
        c1, c2, c3 = st.columns(3)
        d = c1.date_input("Date", to_local(now_utc()).date() + timedelta(days=1))
        t = c2.time_input("Start time", time(18, 0), step=900)
        dur = c3.selectbox("Duration (min)", [30, 45, 60, 90], index=2)
        if st.form_submit_button("Add slot", type="primary"):
            ok, msg = tutoring.add_slot(uid, datetime.combine(d, t), dur)
            (st.success if ok else st.error)(msg)
            if ok:
                st.rerun()
    slots = db.fetch_all("SELECT id,start_at,end_at,status FROM availability_slots WHERE tutor_id=? AND status!='cancelled' "
                         "AND start_at>=? ORDER BY start_at LIMIT 100", (uid, now_iso()))
    if not slots:
        st.info("No upcoming slots yet.")
        return
    st.subheader("Upcoming slots")
    for s in slots:
        c1, c2, c3 = st.columns([3, 1, 1])
        c1.write(f"{fmt_local(s['start_at'])} → {fmt_local(s['end_at'])[-5:]}")
        c2.write(f"`{s['status']}`")
        if s["status"] == "open" and c3.button("Remove", key=f"rm_{s['id']}"):
            ok, msg = tutoring.remove_open_slot(uid, s["id"])
            (st.success if ok else st.error)(msg)
            st.rerun()


def _act(ok_msg, key_prefix=""):
    ok, msg = ok_msg
    (st.success if ok else st.error)(msg)
    if ok:
        st.rerun()


def bookings(user):
    uid = user["id"]
    st.title("Bookings & lessons")
    rows = tutoring.bookings_for(uid, "tutor")
    if not rows:
        st.info("No bookings yet. Once your profile is approved, students can request your open slots.")
        return
    now = now_iso()
    groups = [("Pending requests", [b for b in rows if b["status"] == "requested"]),
              ("Confirmed lessons", [b for b in rows if b["status"] == "confirmed"]),
              ("Completed lessons", [b for b in rows if b["status"] == "completed"])]
    for title, items in groups:
        st.subheader(f"{title} ({len(items)})")
        for b in items:
            with st.container(border=True):
                st.markdown(f"**{b['other_name']}** · {fmt_local(b['start_at'])} ({tz_label()})")
                _student_panel(uid, b["other_id"])
                if b["status"] == "requested":
                    c1, c2, _ = st.columns([1, 1, 3])
                    if c1.button("Confirm", key=f"ok_{b['id']}", type="primary"):
                        _act(tutoring.tutor_decide(uid, b["id"], True))
                    if c2.button("Decline", key=f"no_{b['id']}"):
                        _act(tutoring.tutor_decide(uid, b["id"], False))
                else:
                    with st.form(f"notes_{b['id']}"):
                        notes = st.text_area("Lesson notes", b["tutor_notes"] or "", max_chars=2000)
                        task = st.text_input("Follow-up task for the student", b["follow_up_task"] or "", max_chars=500)
                        if st.form_submit_button("Save notes"):
                            ok, msg = tutoring.save_lesson_notes(uid, b["id"], notes, task)
                            (st.success if ok else st.error)(msg)
                    if b["status"] == "confirmed":
                        c1, c2, _ = st.columns([1, 1, 3])
                        if b["start_at"] <= now and c1.button("Mark completed", key=f"done_{b['id']}", type="primary"):
                            _act(tutoring.complete_booking(uid, b["id"]))
                        if c2.button("Cancel lesson", key=f"tc_{b['id']}"):
                            _act(tutoring.cancel_booking(uid, "tutor", b["id"], "Cancelled by tutor"))
                    if b["rating"]:
                        st.caption(f"Student rating: {b['rating']}/5")


def _student_panel(tutor_id, student_id):
    """Show only what's needed for teaching. Progress data requires a confirmed/completed lesson."""
    p = db.fetch_one("SELECT cefr_level,goals,preferred_period FROM student_profiles WHERE user_id=?", (student_id,)) or {}
    st.caption(f"Level {p.get('cefr_level', '?')} · Goals: {', '.join(split_csv(p.get('goals', ''))) or 'not set'}")
    if tutoring.tutor_can_view_student(tutor_id, student_id):
        h = learning.assessment_history(student_id)
        if not h.empty:
            last = h.iloc[-1]
            st.caption(f"Latest diagnostic: overall {last['Overall %']:.0f}% · vocabulary {last['Vocabulary %']:.0f}% · "
                       f"grammar {last['Grammar %']:.0f}%")
        st.caption(f"Activities in the last 30 days: {learning.student_stats(student_id)['activities_30d']}")
