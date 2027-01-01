"""Student pages: dashboard, profile, diagnostic, libraries, quizzes, object practice, progress, tutors, bookings."""
import hashlib
import random

import pandas as pd
import streamlit as st

import analytics
import db
import learning
import tutoring
import vision
from config import CEFR_LEVELS, CV_CONF_THRESHOLD, GOALS, MAX_UPLOAD_MB, PERIODS
from utils import fmt_date, fmt_local, now_iso, split_csv, tz_label
from views.common import esc, goto, open_activity, quiz_flow


# ====================================================================== dashboard
def dashboard(user):
    uid = user["id"]
    st.title(f"Welcome back, {user['name'].split()[0]} 👋")
    s = learning.student_stats(uid)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Latest diagnostic", f"{s['latest_pct']:.0f}%" if s["latest_pct"] is not None else "-",
              help="Overall score of your most recent diagnostic assessment.")
    c2.metric("Activities (30 days)", s["activities_30d"])
    c3.metric("Practice days (7 days)", s["practice_days_7d"])
    c4.metric("Upcoming lessons", s["upcoming"])

    st.subheader("Suggested next steps")
    if s["n_assessments"] == 0:
        st.info("Take the short diagnostic so LinguaLearn can suggest topics and tutors that fit you.")
        st.button("Start the diagnostic", on_click=goto, args=("Diagnostic assessment",), type="primary")
    else:
        weak = learning.weak_topics(uid)
        if not weak:
            st.success("Nice work - no weak topics detected. Try a higher-level activity or the object practice.")
        for w in weak:
            col_a, col_b = st.columns([4, 1])
            col_a.write(f"**{w['topic']}** ({w['skill']}) - recent score {w['pct']:.0%}")
            if w["activity_id"]:
                col_b.button("Practise", key=f"dash_w_{w['activity_id']}", on_click=open_activity, args=(w["activity_id"],))
    prof = tutoring.student_profile(uid)
    st.caption(f"Your level: **{prof['cefr_level']}** · Goals: {', '.join(prof['goals']) or 'not set'} · "
               f"Preferred time: {prof['preferred_period'] or 'any'}")

    st.subheader("Upcoming lessons")
    ups = [b for b in tutoring.bookings_for(uid, "student") if b["status"] in ("requested", "confirmed")
           and b["start_at"] >= now_iso()]
    if ups:
        st.dataframe(pd.DataFrame([{"When": f"{fmt_local(b['start_at'])} ({tz_label()})", "Tutor": b["other_name"],
                                    "Status": b["status"]} for b in ups]), hide_index=True)
    else:
        st.caption("No upcoming lessons.")
        st.button("Find a tutor", on_click=goto, args=("Find tutors",))


# ====================================================================== profile
def profile(user):
    st.title("My profile & goals")
    p = db.fetch_one("SELECT * FROM student_profiles WHERE user_id=?", (user["id"],)) or {}
    with st.form("profile_form"):
        cefr = st.selectbox("Current / estimated level", CEFR_LEVELS,
                            index=CEFR_LEVELS.index(p.get("cefr_level", "A1")))
        goals = st.multiselect("Learning goals", GOALS, default=[g for g in split_csv(p.get("goals", "")) if g in GOALS])
        periods = ["No preference"] + PERIODS
        cur = p.get("preferred_period") or "No preference"
        period = st.selectbox(f"Preferred lesson time ({tz_label()})", periods, index=periods.index(cur) if cur in periods else 0)
        research = st.checkbox("I agree that my de-identified learning records may be used for the project's "
                               "analytics (optional).", value=bool(p.get("research_consent", 0)))
        if st.form_submit_button("Save profile", type="primary"):
            db.execute("UPDATE student_profiles SET cefr_level=?, goals=?, preferred_period=?, research_consent=? "
                       "WHERE user_id=?", (cefr, ",".join(goals), "" if period == "No preference" else period,
                                           int(research), user["id"]))
            st.session_state.pop("reco_saved", None)
            st.success("Profile saved.")
    st.caption("Camera consent is managed on the Object practice page.")


# ====================================================================== diagnostic
def diagnostic(user):
    uid = user["id"]
    st.title("Diagnostic assessment")
    st.caption("16 short questions on vocabulary and grammar (A1-B1). Results are an advisory placement, not an "
               "official CEFR result. You can retake it to track progress.")
    assess = learning.latest_assessment()
    if not assess:
        st.warning("No assessment has been published yet.")
        return
    tab_take, tab_hist = st.tabs(["Take the assessment", "My results"])
    with tab_take:
        def save(sid, parent_id, started, details, score, max_score):
            learning.save_assessment_attempt(sid, parent_id, started, details, score, max_score)
        quiz_flow(f"diag{assess['id']}", "assessment", assess["id"], uid, save, learning)
    with tab_hist:
        hist = learning.assessment_history(uid)
        if hist.empty:
            st.info("No results yet.")
            return
        last = hist.iloc[-1]
        st.metric("Latest overall score", f"{last['Overall %']:.0f}%",
                  delta=None if len(hist) < 2 else f"{last['Overall %'] - hist.iloc[-2]['Overall %']:+.0f} pts vs previous")
        st.write(f"Suggested placement (advisory): **{learning.suggest_level(last['Overall %'] / 100)}**")
        st.line_chart(hist.set_index("date")[["Overall %", "Vocabulary %", "Grammar %"]])
        topics = learning.latest_topic_results(uid)
        topics = topics[topics["topic"] != "Overall"]
        if not topics.empty:
            st.markdown("**Latest results by topic**")
            t = topics.assign(Score=topics["score"].astype(str) + "/" + topics["max_score"].astype(str),
                              Percent=(topics["pct"] * 100).round(0))
            st.dataframe(t[["skill", "topic", "Score", "Percent"]].rename(columns={"skill": "Skill", "topic": "Topic"}),
                         hide_index=True)


# ====================================================================== vocabulary
def vocabulary(user):
    uid = user["id"]
    st.title("Vocabulary library")
    saved = learning.saved_ids(uid)
    tab_all, tab_saved = st.tabs(["Browse words", f"Saved words ({len(saved)})"])
    with tab_all:
        topics = [r["topic"] for r in db.fetch_all("SELECT DISTINCT topic FROM vocabulary_items WHERE is_published=1 ORDER BY topic")]
        c1, c2, c3 = st.columns([1, 2, 2])
        level = c1.selectbox("Level", ["All"] + CEFR_LEVELS)
        topic = c2.selectbox("Topic", ["All"] + topics)
        q = c3.text_input("Search word or meaning")
        sql, params = "SELECT * FROM vocabulary_items WHERE is_published=1", []
        if level != "All":
            sql += " AND level=?"; params.append(level)
        if topic != "All":
            sql += " AND topic=?"; params.append(topic)
        if q.strip():
            sql += " AND (word LIKE ? OR definition LIKE ?)"; params += [f"%{q.strip()}%"] * 2
        items = db.fetch_all(sql + " ORDER BY level, topic, word", params)
        per_page = 12
        pages = max(1, -(-len(items) // per_page))
        page = st.number_input("Page", 1, pages, 1) if pages > 1 else 1
        st.caption(f"{len(items)} word(s)")
        for v in items[(page - 1) * per_page: page * per_page]:
            with st.expander(f"{v['word']}  ·  {v['level']}  ·  {v['topic']}"):
                st.write(v["definition"])
                st.write(f"*Example:* {v['example_sentence']}")
                label = "★ Saved - remove" if v["id"] in saved else "☆ Save word"
                if st.button(label, key=f"sv_{v['id']}"):
                    learning.toggle_saved(uid, v["id"])
                    st.rerun()
    with tab_saved:
        if not saved:
            st.info("Save words from the library to review them here.")
        else:
            rows = db.fetch_all(f"SELECT word,definition,example_sentence,level FROM vocabulary_items WHERE id IN "
                                f"({','.join('?' * len(saved))}) ORDER BY word", list(saved))
            st.dataframe(pd.DataFrame(rows).rename(columns={"word": "Word", "definition": "Meaning",
                                                            "example_sentence": "Example", "level": "Level"}),
                         hide_index=True)


# ====================================================================== grammar
def grammar(user):
    st.title("Grammar library")
    topics = db.fetch_all("SELECT * FROM grammar_topics WHERE is_published=1 ORDER BY level, id")
    if not topics:
        st.info("No grammar topics yet.")
        return
    lvl = st.selectbox("Level", ["All"] + CEFR_LEVELS)
    if lvl != "All":
        topics = [t for t in topics if t["level"] == lvl]
    if not topics:
        st.info("No topics at this level.")
        return
    sel = st.selectbox("Topic", topics, format_func=lambda t: f"{t['level']} · {t['title']}")
    st.subheader(sel["title"])
    st.markdown(sel["explanation"])
    st.markdown("**Examples**")
    for ex in sel["examples"].split("|"):
        st.markdown(f"- {ex}")
    act = learning.activity_for_topic(sel["title"], "grammar")
    if act:
        st.button("Practise this topic", on_click=open_activity, args=(act["id"],), type="primary")


# ====================================================================== practice quizzes
def practice(user):
    uid = user["id"]
    st.title("Practice quizzes")
    acts = learning.list_activities()
    if not acts:
        st.info("No activities available.")
        return
    c1, c2 = st.columns(2)
    kind = c1.selectbox("Type", ["All", "vocabulary", "grammar"], key="practice_kind")
    level = c2.selectbox("Level", ["All"] + CEFR_LEVELS, key="practice_level")
    shown = [a for a in acts if (kind == "All" or a["type"] == kind) and (level == "All" or a["level"] == level)]
    if not shown:
        st.info("No activities match these filters.")
        return
    ids = [a["id"] for a in shown]
    if st.session_state.get("practice_activity") not in ids:
        st.session_state["practice_activity"] = ids[0]
    by_id = {a["id"]: a for a in shown}
    aid = st.selectbox("Activity", ids, key="practice_activity",
                       format_func=lambda i: f"{by_id[i]['title']} · {by_id[i]['n_questions']} questions")
    st.divider()

    def save(sid, parent_id, started, details, score, max_score):
        learning.save_activity_attempt(sid, parent_id, started, details, score, max_score)
    quiz_flow(f"act{aid}", "activity", aid, uid, save, learning)


# ====================================================================== object practice (computer vision)
def object_practice(user):
    uid = user["id"]
    st.title("Object vocabulary practice 📷")
    st.caption("Show any everyday object to identify it and practise English vocabulary "
               "(open-vocabulary fallback enabled alongside local detection).")
    prof = db.fetch_one("SELECT camera_consent FROM student_profiles WHERE user_id=?", (uid,)) or {}
    if not prof.get("camera_consent"):
        st.info("**Before using the camera or uploads** - what happens to your image:\n\n"
                "- It is analysed in memory (resized before any check).\n"
                "- **The image is not saved.** Only the detected word, confidence and time are logged.\n"
                "- Results can be wrong; you can always pick a word manually.")
        if st.button("I understand and consent", type="primary"):
            db.execute("UPDATE student_profiles SET camera_consent=1 WHERE user_id=?", (uid,))
            st.rerun()
        with st.expander("Or practise without a camera"):
            _manual_picker(uid)
        return

    model, msg = vision.load_detector()
    if model is None:
        st.caption(f"Local YOLO not active ({msg}) — using open-vocabulary / manual fallback.")

    src = st.radio("Image source", ["Upload a photo", "Use camera"], horizontal=True)
    data = None
    if src == "Upload a photo":
        up = st.file_uploader(f"JPEG, PNG or WebP (max {MAX_UPLOAD_MB} MB)", type=["jpg", "jpeg", "png", "webp"])
        data = up.getvalue() if up else None
    else:
        cam = st.camera_input("Take a picture of one object")
        data = cam.getvalue() if cam else None

    if data:
        digest = hashlib.sha256(data).hexdigest()
        if st.session_state.get("cv_digest") != digest:
            img, err = vision.validate_image(data)
            if err:
                st.error(err)
                st.session_state.pop("cv_digest", None)
            else:
                with st.spinner("Identifying object..."):
                    result = vision.detect(img, open_vocab=True)
                logs = {}
                for d in result.get("detections", []):
                    lbl = d["class_label"]
                    logs[lbl] = logs.get(lbl) or vision.log_recognition(
                        uid, lbl, d["confidence"], result["model_version"]
                    )
                has_boxes = any("box" in d and len(d["box"]) == 4 for d in result.get("detections", []))
                preview = vision.annotate(img, result["detections"]) if has_boxes else img
                st.session_state.update({
                    "cv_digest": digest,
                    "cv_result": result,
                    "cv_logs": logs,
                    "cv_image": preview,
                })
        result = st.session_state.get("cv_result")
        if result and st.session_state.get("cv_digest") == digest:
            _show_detection(uid, result)
    st.divider()
    with st.expander("Pick a word manually (always available)"):
        _manual_picker(uid)


def _show_detection(uid, result):
    st.image(st.session_state["cv_image"], caption="Analysed in memory - this image is not stored.")
    if result["status"] in ("model_unavailable", "error") and not result.get("detections"):
        st.warning(result["message"] or "Detection is unavailable. Please choose a word manually below.")
        return
    dets = result.get("detections", [])
    if not dets:
        st.info("No object could be identified. Try a clearer, well-lit photo with the object in the centre - "
                "or choose a word manually below.")
        return
    st.caption(f"Source: {result['model_version']} · {result['inference_ms']} ms")
    best_per_class = {}
    for d in dets:
        best_per_class.setdefault(d["class_label"], d)
    options = list(best_per_class)

    def label(c):
        d = best_per_class[c]
        v = vision.vocab_for_class(c)
        tag = "" if vision.is_confident(d) else ", uncertain"
        vocab_tag = "" if (v or d.get("in_vocab")) else ", new word"
        return f"{v['word'] if v else c} ({d['confidence']:.0%}{tag}{vocab_tag})"

    if len(options) > 1:
        st.write("Several objects were found. Pick one to practise:")
    choice = st.radio("Detected object", options, format_func=label, horizontal=True, key="cv_choice")
    d = best_per_class[choice]
    if not vision.is_confident(d):
        st.warning(f"I'm not sure about this one (below {CV_CONF_THRESHOLD:.0%} confidence). "
                   "Check the word card - if it looks wrong, try another photo or pick manually.")

    v = vision.vocab_for_class(choice)
    if v:
        _word_card_and_quiz(uid, v, st.session_state["cv_logs"].get(choice), key=f"cv_{choice}")
        return

    fallback_vocab = {
        "id": None,
        "word": choice,
        "level": "Open-vocab",
        "object_class": choice,
        "definition": d.get("definition") or f"An everyday object identified as '{choice}'.",
        "example_sentence": d.get("example_sentence") or f"I can see a {choice} in this picture.",
    }
    st.info("Not in the pre-loaded vocabulary library yet — practising with an on-the-fly card.")
    _word_card_and_quiz(uid, fallback_vocab, st.session_state["cv_logs"].get(choice), key=f"cv_open_{choice}")


def _manual_picker(uid):
    items = vision.supported_vocab()
    if not items:
        st.info("No object vocabulary available.")
        return
    v = st.selectbox("Word", items, format_func=lambda x: x["word"], key="manual_word")
    _word_card_and_quiz(uid, v, None, key=f"man_{v['id']}", manual=True)


def _word_card_and_quiz(uid, v, log_id, key, manual=False):
    vocab_id = v.get("id")
    if vocab_id is not None:
        saved = vocab_id in learning.saved_ids(uid)
        if st.button("★ Saved" if saved else "☆ Save word", key=f"{key}_save"):
            learning.toggle_saved(uid, vocab_id)
            st.rerun()
    else:
        st.caption("Save-to-library is only available for published vocabulary entries.")
    st.markdown(f"### {v['word']}  ·  {v['level']}")
    st.write(v["definition"])
    st.write(f"*Example:* {v['example_sentence']}")
    qkey, rkey = f"{key}_q", f"{key}_res"
    if qkey not in st.session_state:
        st.session_state[qkey] = vision.build_word_question(v, random.Random())
    q = st.session_state[qkey]
    with st.form(f"{key}_form"):
        st.markdown(f"**Practice:** {esc(q['text'])}")
        ans = st.radio("Choose the word", q["options"], index=None, key=f"{key}_ans", label_visibility="collapsed")
        go = st.form_submit_button("Check", type="primary")
    if go:
        if not ans:
            st.warning("Choose an answer first.")
        else:
            ok = ans == q["answer"]
            if manual:
                log_id = vision.log_recognition(uid, v["object_class"], None, "manual-selection")
            if log_id:
                vision.record_outcome(log_id, uid, ok)
            st.session_state[rkey] = ok
            if not ok:
                st.session_state[qkey] = vision.build_word_question(v, random.Random())
    if rkey in st.session_state:
        if st.session_state[rkey]:
            st.success("Correct! 🎉")
        else:
            st.error("Not quite - read the example sentence again and try the new question.")


# ====================================================================== progress
def progress(user):
    uid = user["id"]
    st.title("My progress")
    hist = learning.assessment_history(uid)
    t1, t2, t3, t4 = st.tabs(["Diagnostics", "Practice activity", "Object practice", "Learning pattern (advisory)"])
    with t1:
        if hist.empty:
            st.info("Take the diagnostic to see your score history.")
        else:
            st.line_chart(hist.set_index("date")[["Overall %", "Vocabulary %", "Grammar %"]])
            st.dataframe(hist.drop(columns=["attempt_id"]), hide_index=True)
    with t2:
        wk = learning.weekly_activity(uid)
        if wk.empty:
            st.info("Complete a quiz to start building your history.")
        else:
            st.bar_chart(wk.set_index("week")["Activities completed"])
            st.line_chart(wk.set_index("week")["Average score %"])
        ap = learning.activity_topic_performance(uid)
        ap = ap[ap["topic"] != "Object practice"] if not ap.empty else ap
        if not ap.empty:
            st.markdown("**Average score by topic**")
            st.dataframe(ap.assign(**{"score %": (ap["pct"] * 100).round(0)}).drop(columns=["pct"])
                         .sort_values("score %"), hide_index=True)
    with t3:
        logs = db.fetch_all("SELECT predicted_class,model_version,timestamp,activity_outcome,retry_count FROM recognition_logs "
                            "WHERE student_id=? ORDER BY timestamp DESC LIMIT 100", (uid,))
        if not logs:
            st.info("No object practice yet.")
        else:
            st.dataframe(pd.DataFrame(logs).rename(columns={"predicted_class": "Object", "model_version": "Source",
                                                            "timestamp": "Time (UTC)", "activity_outcome": "Quiz result",
                                                            "retry_count": "Retries"}), hide_index=True)
            st.caption("Recognising an object is a vocabulary prompt - it is not proof that a word is mastered.")
    with t4:
        rec = analytics.latest_progress_record(uid)
        if not rec:
            st.info("No analysis has been generated for you yet. An administrator runs the analytics periodically.")
        else:
            st.caption(f"Generated {fmt_date(rec['generated_at'])} · window: {rec['period']}")
            if rec["cluster_label"]:
                st.markdown(f"**Learner group (exploratory):** {rec['cluster_label']}")
            if rec["probabilities"]:
                st.markdown("**Possible direction of your next diagnostic (model estimate):**")
                st.bar_chart(pd.Series(rec["probabilities"]))
            else:
                st.caption("An outlook needs at least two diagnostic attempts.")
            st.warning("These are statistical estimates from a small prototype dataset. They can be wrong, are not "
                       "grades and are not a judgement about you.")


# ====================================================================== tutors
def tutor_card(t, uid, key, show_score=True):
    with st.container(border=True):
        c1, c2 = st.columns([3, 1])
        rating = f"⭐ {t['avg_rating']:.1f} ({t['n_reviews']})" if t["avg_rating"] else "No reviews yet"
        c1.markdown(f"**{t['name']}** · {rating}")
        c1.caption(f"${t['hourly_rate']:.0f}/hour · {t['teaching_mode']}")
        c1.write(t["bio"])
        c1.caption("Teaches: " + " · ".join(f"{s['skill']} ({s['bands'].replace(',', '/')})" for s in t["specs"]))
        if show_score and "score" in t:
            c2.metric("Match", f"{t['score'] * 100:.0f}%")
            st.write(t["explanation"])
            with st.expander("How this score was calculated"):
                comp = t["components"]
                st.dataframe(pd.DataFrame({"Factor": ["Learning goal", "Proficiency level", "Skill need", "Availability"],
                                           "Match (0-1)": [round(comp[k], 2) for k in ("goal", "level", "skill", "time")]}),
                             hide_index=True)
                st.caption("Weighted content-based score - not a measure of teaching quality.")
        with st.expander(f"Available slots ({len(t['slots'])}) - times in {tz_label()}"):
            for s in t["slots"][:8]:
                a, b = st.columns([3, 1])
                a.write(fmt_local(s["start_at"]))
                if b.button("Request", key=f"{key}_slot{s['id']}"):
                    ok, msg = tutoring.request_booking(uid, s["id"])
                    (st.success if ok else st.error)(msg)
                    if ok:
                        st.rerun()
            if len(t["slots"]) > 8:
                st.caption(f"+ {len(t['slots']) - 8} more slots")


def find_tutors(user):
    uid = user["id"]
    st.title("Find a tutor")
    need, v, g = learning.skill_need(uid)
    prof = tutoring.student_profile(uid)
    st.caption(f"Ranking uses your level (**{prof['cefr_level']}**), goals ({', '.join(prof['goals']) or 'none set'}), "
               f"preferred time ({prof['preferred_period'] or 'any'})"
               + (f" and your latest diagnostic gap (**{need}**)." if need else "."))
    ranked = tutoring.recommend_for_student(uid, save=not st.session_state.get("reco_saved"))
    st.session_state["reco_saved"] = True
    if not ranked:
        st.info("No tutors have open slots right now. Please check back soon.")
        return
    tab_rec, tab_all = st.tabs(["Recommended for you", "Browse & filter"])
    with tab_rec:
        for t in ranked[:5]:
            tutor_card(t, uid, key=f"rec{t['id']}")
        st.caption("Recommendations are advisory. Weights: " + ", ".join(
            f"{k} {w:.0%}" for k, w in tutoring.get_weights().items()))
    with tab_all:
        c1, c2, c3, c4 = st.columns(4)
        skill = c1.selectbox("Skill", ["Any"] + GOALS)
        band = c2.selectbox("Level taught", ["Any"] + CEFR_LEVELS)
        mode = c3.selectbox("Mode", ["Any", "Online", "In person"])
        max_rate = c4.number_input("Max $/hour", 5, 200, 100)
        rows = [t for t in ranked
                if t["hourly_rate"] <= max_rate
                and (skill == "Any" or any(s["skill"] == skill for s in t["specs"]))
                and (band == "Any" or any(band in split_csv(s["bands"]) for s in t["specs"]))
                and (mode == "Any" or mode in t["teaching_mode"])]
        per_page = 5
        pages = max(1, -(-len(rows) // per_page))
        page = st.number_input("Page", 1, pages, 1, key="tutor_page") if pages > 1 else 1
        st.caption(f"{len(rows)} tutor(s)")
        for t in rows[(page - 1) * per_page: page * per_page]:
            tutor_card(t, uid, key=f"all{t['id']}", show_score=False)


def bookings(user):
    uid = user["id"]
    st.title("My bookings")
    rows = tutoring.bookings_for(uid, "student")
    if not rows:
        st.info("You have no bookings yet.")
        st.button("Find a tutor", on_click=goto, args=("Find tutors",))
        return
    for b in rows:
        with st.container(border=True):
            st.markdown(f"**{b['other_name']}** · {fmt_local(b['start_at'])} ({tz_label()}) · `{b['status']}`")
            if b["status"] in ("requested", "confirmed"):
                reason = st.text_input("Reason (optional)", key=f"cr_{b['id']}", max_chars=200)
                if st.button("Cancel booking", key=f"cb_{b['id']}"):
                    ok, msg = tutoring.cancel_booking(uid, "student", b["id"], reason)
                    (st.success if ok else st.error)(msg)
                    if ok:
                        st.rerun()
            if b["status"] == "completed":
                if b["tutor_notes"]:
                    st.markdown(f"**Tutor notes:** {b['tutor_notes']}")
                if b["follow_up_task"]:
                    st.markdown(f"**Follow-up task:** {b['follow_up_task']}")
                if b["rating"]:
                    st.caption(f"You rated this lesson {b['rating']}/5.")
                else:
                    with st.form(f"rv_{b['id']}"):
                        rating = st.slider("Rating", 1, 5, 5)
                        text = st.text_area("Comment (optional)", max_chars=500)
                        if st.form_submit_button("Submit review"):
                            ok, msg = tutoring.add_review(uid, b["id"], rating, text)
                            (st.success if ok else st.error)(msg)
                            if ok:
                                st.rerun()
            if b["status"] == "cancelled" and b["cancel_reason"]:
                st.caption(f"Reason: {b['cancel_reason']}")
