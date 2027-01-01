"""Administrator pages: aggregate metrics, users, tutor approvals, content, analytics lab, recommendation lab, issues."""
import json
from datetime import timedelta

import pandas as pd
import streamlit as st

import analytics
import auth
import db
import tutoring
import vision
from config import CEFR_LEVELS, DEFAULT_WEIGHTS, GOALS, PERIODS
from utils import fmt_date, now_utc, to_iso


@st.cache_data(ttl=300, show_spinner=False)
def _features(weeks, include_synthetic):
    return analytics.student_feature_table(weeks, include_synthetic)


@st.cache_data(ttl=300, show_spinner=False)
def _cluster(weeks, include_synthetic):
    return analytics.cluster_learners(analytics.student_feature_table(weeks, include_synthetic))


@st.cache_data(ttl=300, show_spinner=False)
def _classify(include_synthetic):
    return analytics.train_progress_models(analytics.build_progress_samples(include_synthetic))


def _n(sql, params=()):
    return db.fetch_one(sql, params)["n"]


# ====================================================================== overview (aggregates only)
def overview(user):
    st.title("Platform overview")
    st.caption("Aggregate figures only - no individual learner records are shown here.")
    real = "is_synthetic=0"
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Students", _n(f"SELECT COUNT(*) n FROM users WHERE role='student' AND {real}"),
              help="Excludes synthetic demo learners.")
    c2.metric("Tutors (approved)", _n("SELECT COUNT(*) n FROM tutor_profiles WHERE approval_status='approved'"))
    c3.metric("Pending tutor approvals", _n("SELECT COUNT(*) n FROM tutor_profiles WHERE approval_status='pending'"))
    c4.metric("Open issue reports", _n("SELECT COUNT(*) n FROM issue_reports WHERE status='open'"))
    d30 = to_iso(now_utc() - timedelta(days=30))
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Activity attempts (30d)", _n("SELECT COUNT(*) n FROM activity_attempts a JOIN users u ON u.id=a.student_id "
                                           f"WHERE u.{real} AND a.completed_at>=?", (d30,)))
    c2.metric("Diagnostics submitted (30d)", _n("SELECT COUNT(*) n FROM assessment_attempts a JOIN users u ON u.id=a.student_id "
                                                f"WHERE u.{real} AND a.submitted_at>=?", (d30,)))
    c3.metric("Object recognitions (30d)", _n("SELECT COUNT(*) n FROM recognition_logs r JOIN users u ON u.id=r.student_id "
                                              f"WHERE u.{real} AND r.timestamp>=?", (d30,)))
    c4.metric("Bookings (all time)", _n("SELECT COUNT(*) n FROM bookings"))
    st.subheader("Bookings by status")
    b = db.fetch_all("SELECT status, COUNT(*) n FROM bookings GROUP BY status")
    if b:
        st.bar_chart(pd.DataFrame(b).set_index("status")["n"])
    st.subheader("Daily activity attempts (last 30 days, real learners)")
    d = db.fetch_all("SELECT substr(a.completed_at,1,10) day, COUNT(*) n FROM activity_attempts a JOIN users u ON u.id=a.student_id "
                     f"WHERE u.{real} AND a.completed_at>=? GROUP BY day ORDER BY day", (d30,))
    if d:
        st.bar_chart(pd.DataFrame(d).set_index("day")["n"])
    else:
        st.caption("No activity from real learners yet.")
    st.subheader("Model runs")
    runs = db.fetch_all("SELECT id,task,model_name,version,n_samples,created_at FROM model_runs ORDER BY id DESC LIMIT 10")
    if runs:
        st.dataframe(pd.DataFrame(runs), hide_index=True)
    else:
        st.caption("No analytics have been run yet.")


# ====================================================================== users
def users(user):
    st.title("User management")
    show_syn = st.checkbox("Include synthetic demo learners", value=False)
    sql = "SELECT id,name,email,role,is_active,is_synthetic,date_joined FROM users"
    if not show_syn:
        sql += " WHERE is_synthetic=0"
    rows = db.fetch_all(sql + " ORDER BY id LIMIT 500")
    st.dataframe(pd.DataFrame(rows).assign(is_active=lambda d: d["is_active"].astype(bool),
                                           is_synthetic=lambda d: d["is_synthetic"].astype(bool)), hide_index=True)
    st.subheader("Change an account")
    others = [r for r in rows if r["id"] != user["id"]]
    if not others:
        return
    target = st.selectbox("Account", others, format_func=lambda r: f"{r['name']} <{r['email']}> · {r['role']}")
    c1, c2 = st.columns(2)
    with c1:
        roles = ["student", "tutor", "admin"]
        new_role = st.selectbox("Role", roles, index=roles.index(target["role"]))
        if st.button("Apply role change") and new_role != target["role"]:
            auth.set_role(target["id"], new_role)
            st.success("Role updated.")
            st.rerun()
    with c2:
        active = bool(target["is_active"])
        if st.button("Deactivate account" if active else "Reactivate account"):
            db.execute("UPDATE users SET is_active=? WHERE id=?", (0 if active else 1, target["id"]))
            st.success("Account updated.")
            st.rerun()
    st.caption("You cannot change your own account here. Deactivated users cannot sign in.")


# ====================================================================== tutor approvals
def approvals(user):
    st.title("Tutor approvals")
    flt = st.radio("Show", ["pending", "approved", "rejected"], horizontal=True)
    rows = db.fetch_all("SELECT u.id,u.name,u.email,tp.bio,tp.experience,tp.hourly_rate,tp.teaching_mode,tp.decision_note "
                        "FROM users u JOIN tutor_profiles tp ON tp.user_id=u.id "
                        "WHERE tp.approval_status=? ORDER BY u.name", (flt,))
    if not rows:
        st.info(f"No {flt} tutor profiles.")
    for t in rows:
        with st.container(border=True):
            st.markdown(f"**{t['name']}** · {t['email']} · ${t['hourly_rate']:.0f}/h · {t['teaching_mode']}")
            st.write(t["bio"] or "_No description_")
            st.caption(f"Experience: {t['experience'] or '-'}")
            specs = db.fetch_all("SELECT skill,bands FROM tutor_specializations WHERE tutor_id=?", (t["id"],))
            st.caption("Specialisations: " + (" · ".join(f"{s['skill']} ({s['bands']})" for s in specs) or "none"))
            note = st.text_input("Decision note", t["decision_note"], key=f"dn_{t['id']}", max_chars=200)
            c1, c2, _ = st.columns([1, 1, 3])
            if flt != "approved" and c1.button("Approve", key=f"ap_{t['id']}", type="primary"):
                if not (t["bio"] and specs):
                    st.error("A profile needs a description and at least one specialisation before approval.")
                else:
                    db.execute("UPDATE tutor_profiles SET approval_status='approved', decision_note=? WHERE user_id=?", (note, t["id"]))
                    st.rerun()
            if flt != "rejected" and c2.button("Reject", key=f"rj_{t['id']}"):
                db.execute("UPDATE tutor_profiles SET approval_status='rejected', decision_note=? WHERE user_id=?", (note, t["id"]))
                st.rerun()


# ====================================================================== content management
def content(user):
    st.title("Content management")
    tab_v, tab_g, tab_a = st.tabs(["Vocabulary", "Grammar topics", "Activities & questions"])
    with tab_v:
        df = pd.DataFrame(db.fetch_all("SELECT id,word,definition,example_sentence,level,topic,object_class,is_published "
                                       "FROM vocabulary_items ORDER BY level, topic, word"))
        df["is_published"] = df["is_published"].astype(bool)
        edited = st.data_editor(df, hide_index=True, disabled=["id", "word", "object_class"], key="vocab_editor",
                                column_config={"level": st.column_config.SelectboxColumn(options=CEFR_LEVELS)})
        if st.button("Save vocabulary changes"):
            changed = 0
            for (_, a), (_, b) in zip(df.iterrows(), edited.iterrows()):
                if not a.equals(b):
                    if b["level"] not in CEFR_LEVELS or not str(b["definition"]).strip():
                        st.error(f"Invalid values for '{a['word']}'.")
                        continue
                    db.execute("UPDATE vocabulary_items SET definition=?,example_sentence=?,level=?,topic=?,is_published=? WHERE id=?",
                               (b["definition"], b["example_sentence"], b["level"], b["topic"], int(b["is_published"]), int(a["id"])))
                    changed += 1
            st.success(f"{changed} item(s) updated.")
        with st.form("add_vocab", clear_on_submit=True):
            st.markdown("**Add a word**")
            c1, c2, c3 = st.columns(3)
            w = c1.text_input("Word")
            lvl = c2.selectbox("Level", CEFR_LEVELS)
            topic = c3.text_input("Topic")
            d = st.text_input("Definition")
            ex = st.text_input("Example sentence (must contain the word)")
            if st.form_submit_button("Add word"):
                if not (w.strip() and d.strip() and ex.strip() and topic.strip()) or w.strip().lower() not in ex.lower():
                    st.error("Fill every field; the example must contain the word.")
                elif db.fetch_one("SELECT id FROM vocabulary_items WHERE word=?", (w.strip(),)):
                    st.error("This word already exists.")
                else:
                    db.execute("INSERT INTO vocabulary_items(word,definition,example_sentence,level,topic) VALUES(?,?,?,?,?)",
                               (w.strip(), d.strip(), ex.strip(), lvl, topic.strip()))
                    st.success("Word added.")
                    st.rerun()
    with tab_g:
        df = pd.DataFrame(db.fetch_all("SELECT id,title,level,category,explanation,examples,is_published "
                                       "FROM grammar_topics ORDER BY level,id"))
        df["is_published"] = df["is_published"].astype(bool)
        edited = st.data_editor(df, hide_index=True, disabled=["id", "title"], key="gram_editor",
                                column_config={"level": st.column_config.SelectboxColumn(options=CEFR_LEVELS)})
        if st.button("Save grammar changes"):
            n = 0
            for (_, a), (_, b) in zip(df.iterrows(), edited.iterrows()):
                if not a.equals(b) and b["level"] in CEFR_LEVELS:
                    db.execute("UPDATE grammar_topics SET level=?,category=?,explanation=?,examples=?,is_published=? WHERE id=?",
                               (b["level"], b["category"], b["explanation"], b["examples"], int(b["is_published"]), int(a["id"])))
                    n += 1
            st.success(f"{n} topic(s) updated.")
    with tab_a:
        acts = db.fetch_all("SELECT a.id,a.title,a.type,a.level,a.topic,a.is_published,"
                            "(SELECT COUNT(*) FROM questions q WHERE q.parent_type='activity' AND q.parent_id=a.id) n_questions "
                            "FROM learning_activities a ORDER BY a.level,a.type,a.title")
        st.dataframe(pd.DataFrame(acts).assign(is_published=lambda d: d["is_published"].astype(bool)), hide_index=True)
        sel = st.selectbox("Activity", acts, format_func=lambda a: a["title"])
        pub = st.checkbox("Published", value=bool(sel["is_published"]), key=f"pub_{sel['id']}")
        if pub != bool(sel["is_published"]) and st.button("Update publish status"):
            db.execute("UPDATE learning_activities SET is_published=? WHERE id=?", (int(pub), sel["id"]))
            st.rerun()
        with st.expander("Answer key (admin only)"):
            qs = db.fetch_all("SELECT id,question_text,question_type,options,answer FROM questions "
                              "WHERE parent_type='activity' AND parent_id=?", (sel["id"],))
            if qs:
                st.dataframe(pd.DataFrame(qs), hide_index=True)
            else:
                st.caption("No questions.")
        with st.form(f"addq_{sel['id']}", clear_on_submit=True):
            st.markdown("**Add a multiple-choice question**")
            text = st.text_input("Question (use ___ for a blank)")
            opts = [st.text_input(f"Option {i}", key=f"aq_o{i}_{sel['id']}") for i in range(1, 5)]
            ans = st.selectbox("Correct option number", [1, 2, 3, 4])
            expl = st.text_input("Explanation")
            if st.form_submit_button("Add question"):
                o = [x.strip() for x in opts]
                if not text.strip() or not all(o) or len(set(x.lower() for x in o)) < 4:
                    st.error("Provide a question and four different options.")
                else:
                    db.execute("INSERT INTO questions(parent_type,parent_id,skill,topic,level,question_text,question_type,options,"
                               "answer,explanation) VALUES('activity',?,?,?,?,?,'mcq',?,?,?)",
                               (sel["id"], sel["type"], sel["topic"], sel["level"], text.strip(), json.dumps(o), o[ans - 1], expl.strip()))
                    st.success("Question added.")
                    st.rerun()


# ====================================================================== analytics lab
def analytics_lab(user):
    st.title("Analytics lab")
    st.warning("**Prototype data notice.** The demo database contains *synthetic* learners generated for demonstration "
               "(users named 'Synthetic Learner NNN'). Results below show that the pipeline works - they are **not** "
               "evidence about real learners. Untick the box to analyse real records only.")
    c1, c2 = st.columns(2)
    inc = c1.checkbox("Include synthetic demo learners", value=True)
    weeks = c2.slider("Feature window (weeks)", 4, 26, 12)
    if st.button("Refresh analysis (clears cache)"):
        st.cache_data.clear()
        st.rerun()
    tabs = st.tabs(["Dataset", "A · Clustering", "B · Progress classifier", "Run & save", "C · Recommendation lab", "System status"])
    feats = _features(weeks, inc)
    with tabs[0]:
        st.write(f"**{len(feats)}** learners with at least one diagnostic result.")
        if feats.empty:
            st.info("No data yet.")
        else:
            cols = ["learner_key"] + analytics.CLUSTER_FEATURES + ["n_assessments", "avg_activity_pct"]
            st.dataframe(feats[cols].round(3), hide_index=True)
            st.download_button("Download de-identified CSV", feats[cols].round(4).to_csv(index=False).encode(),
                               "lingualearn_features.csv", "text/csv")
        st.markdown("**Data dictionary**")
        st.dataframe(analytics.DATA_DICTIONARY, hide_index=True)
    with tabs[1]:
        res = _cluster(weeks, inc)
        if not res["ok"]:
            st.info(res["reason"])
        else:
            st.write(f"K-Means with **k = {res['k']}** (chosen by silhouette among eligible k; silhouette "
                     f"{res['silhouette_selected']:.2f}). Features used: {', '.join(res['features_used'])}."
                     + (f" Excluded as near-constant: {', '.join(res['features_excluded'])}." if res["features_excluded"] else ""))
            st.dataframe(res["silhouette"].round(3), hide_index=True)
            st.markdown("**Cluster profiles** (feature means) - descriptions are generated from the data, not assumed.")
            st.dataframe(res["profile"])
            st.scatter_chart(res["plot"], x="PC1", y="PC2", color="cluster")
            st.caption(f"Missing values imputed (median): {res['n_missing_imputed']}. Clusters are exploratory, "
                       "not permanent labels about students.")
    with tabs[2]:
        res = _classify(inc)
        if not res["ok"]:
            st.info(res["reason"])
        else:
            st.write(f"{res['n_samples']} samples from {res['n_learners']} learners · train {res['n_train']} / test {res['n_test']} "
                     "(split by learner). Target = change from the latest to the next diagnostic.")
            st.write("Class distribution:", res["class_distribution"])
            st.dataframe(res["results"].round(3))
            st.write(f"Model selected by cross-validated macro-F1 on the training side: **{res['best']}**. "
                     "Test metrics above are on learners the models never saw.")
            st.markdown(f"**Confusion matrix - {res['best']}**")
            st.dataframe(res["confusion"][res["best"]])
            if res["importance"] is not None:
                st.markdown("**Feature importance**")
                st.bar_chart(res["importance"])
            base = res["results"].loc["Baseline (most frequent)", "macro F1 (test)"]
            top = res["results"].loc[res["best"], "macro F1 (test)"]
            if top < base + 0.10:
                st.warning("The best model is not clearly better than the baseline. Treat this as a feasibility "
                           "experiment and avoid strong predictive claims.")
            st.caption("Leakage guard: predictors use only records up to the prediction point; the target uses the next "
                       "diagnostic only; no learner appears in both train and test.")
    with tabs[3]:
        st.write("Generate and store a cluster label and (where possible) a progress outlook for each learner. "
                 "Students see their own result on the Progress page.")
        if st.button("Run analytics and save", type="primary"):
            with st.spinner("Running..."):
                out = analytics.generate_progress_records(weeks, inc)
            st.cache_data.clear()
            st.success(f"Saved {out['records']} progress records · clustering: {'ok' if out['clustering'] else 'skipped'} · "
                       f"classification: {'ok' if out['classification'] else 'skipped'}.")
            if out["reason"]:
                st.info(out["reason"])
        runs = db.fetch_all("SELECT id,task,model_name,version,training_window,n_samples,metrics,created_at "
                            "FROM model_runs ORDER BY id DESC LIMIT 20")
        if runs:
            st.dataframe(pd.DataFrame(runs), hide_index=True)
    with tabs[4]:
        _reco_lab()
    with tabs[5]:
        model, msg = vision.load_detector()
        if model is None:
            st.warning(f"Object detector not loaded: {msg}")
            if st.button("Retry loading detector"):
                vision.load_detector.cache_clear()
                st.rerun()
        else:
            cov = vision.class_coverage(model)
            st.success(f"Detector loaded: {vision.model_version()}")
            st.write("Supported classes covered:", cov["supported"], "· missing:", cov["missing"] or "none")
        st.caption("Evaluate the detector with your own labelled test images (precision/recall, latency) before making "
                   "accuracy claims.")


def _reco_lab():
    st.markdown("**Tutor ranking weights** (normalised to sum to 1; stored for all students)")
    cur = tutoring.get_weights()
    c = st.columns(4)
    w = {k: c[i].slider(k, 0.0, 1.0, float(round(cur[k], 2)), 0.05, key=f"w_{k}") for i, k in enumerate(DEFAULT_WEIGHTS)}
    norm = tutoring.normalise_weights(w)
    st.caption("Effective: " + ", ".join(f"{k} {v:.0%}" for k, v in norm.items()) +
               " - example defaults, not empirically validated.")
    b1, b2 = st.columns(2)
    if b1.button("Save weights"):
        db.set_setting("reco_weights", norm)
        st.success("Saved.")
    if b2.button("Reset to defaults"):
        db.set_setting("reco_weights", DEFAULT_WEIGHTS)
        for k in DEFAULT_WEIGHTS:
            st.session_state.pop(f"w_{k}", None)
        st.rerun()
    st.markdown("**Try a learner profile**")
    d1, d2, d3, d4 = st.columns(4)
    cefr = d1.selectbox("Level", CEFR_LEVELS, key="lab_cefr")
    goals = d2.multiselect("Goals", GOALS, default=["Conversation"], key="lab_goals")
    period = d3.selectbox("Preferred time", ["Any"] + PERIODS, key="lab_period")
    need = d4.selectbox("Skill gap", ["none", "vocabulary", "grammar"], key="lab_need")
    ranked = tutoring.rank_tutors({"cefr_level": cefr, "goals": goals, "preferred_period": "" if period == "Any" else period},
                                  None if need == "none" else need, norm)
    if ranked:
        st.dataframe(pd.DataFrame([{"Tutor": t["name"], "Score": round(t["score"], 3), "Goal": round(t["components"]["goal"], 2),
                                    "Level": round(t["components"]["level"], 2), "Skill": round(t["components"]["skill"], 2),
                                    "Time": round(t["components"]["time"], 2), "Why": t["explanation"]} for t in ranked]),
                     hide_index=True)
        st.caption("Only approved tutors with at least one open, bookable slot appear (hard constraints).")
    else:
        st.info("No eligible tutors.")


# ====================================================================== issues
def issues(user):
    st.title("Issue reports")
    flt = st.radio("Show", ["open", "resolved"], horizontal=True)
    rows = db.fetch_all("SELECT r.id,r.category,r.description,r.created_at,u.name FROM issue_reports r "
                        "JOIN users u ON u.id=r.reporter_id WHERE r.status=? ORDER BY r.id DESC", (flt,))
    if not rows:
        st.info(f"No {flt} reports.")
    for r in rows:
        with st.container(border=True):
            st.markdown(f"**{r['category']}** · from {r['name']} · {fmt_date(r['created_at'])}")
            st.write(r["description"])
            if flt == "open" and st.button("Mark resolved", key=f"res_{r['id']}"):
                db.execute("UPDATE issue_reports SET status='resolved' WHERE id=?", (r["id"],))
                st.rerun()
