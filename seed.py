"""First-run seeding: curated content, demo accounts and clearly-labelled SYNTHETIC learners."""
import json
import random
import re
from datetime import datetime, timedelta

import numpy as np

import auth
import db
import seed_data as sd
from config import ADMIN_EMAIL, ADMIN_PASSWORD, CONTENT_VERSION, SEED_DEMO
from utils import local_to_utc, now_utc, to_iso

DEMO_PASSWORDS = {"student": "Student123!", "tutor": "Tutor123!", "admin": "Admin123!"}
DEMO_ACCOUNTS = [
    ("Student", "student@lingualearn.demo", DEMO_PASSWORDS["student"]),
    ("Tutor", "tutor@lingualearn.demo", DEMO_PASSWORDS["tutor"]),
    ("Administrator", "admin@lingualearn.demo", DEMO_PASSWORDS["admin"]),
]


def seed_if_needed() -> None:
    db.init_db()
    if not db.fetch_one("SELECT id FROM vocabulary_items LIMIT 1"):
        seed_content()
    if not db.fetch_one("SELECT id FROM users LIMIT 1"):
        if SEED_DEMO:
            seed_demo()
        elif ADMIN_EMAIL and ADMIN_PASSWORD:
            with db.session() as c:
                c.execute("INSERT INTO users(email,name,password_hash,role,date_joined) VALUES(?,?,?,?,?)",
                          (ADMIN_EMAIL.lower(), "Administrator", auth.hash_password(ADMIN_PASSWORD),
                           "admin", to_iso(now_utc())))


def seed_content() -> None:
    rng = random.Random(2026)
    with db.session() as c:
        for w, d, ex, lvl, topic, obj in sd.VOCAB:
            c.execute("INSERT INTO vocabulary_items(word,definition,example_sentence,level,topic,object_class) "
                      "VALUES(?,?,?,?,?,?)", (w, d, ex, lvl, topic, obj))
        for t, lvl, cat, expl, exs in sd.GRAMMAR:
            c.execute("INSERT INTO grammar_topics(title,explanation,examples,level,category) VALUES(?,?,?,?,?)",
                      (t, expl, exs, lvl, cat))

        by_level, groups = {}, {}
        for v in sd.VOCAB:
            by_level.setdefault(v[3], []).append(v)
            groups.setdefault((v[3], v[4]), []).append(v)
        for (lvl, topic), items in groups.items():
            aid = c.execute("INSERT INTO learning_activities(type,title,level,topic) VALUES('vocabulary',?,?,?)",
                            (f"Vocabulary: {topic} ({lvl})", lvl, topic)).lastrowid
            for w, d, ex, _l, _t, _o in items:
                pool = [x[0] for x in by_level[lvl] if x[0] != w]
                opts = rng.sample(pool, 3) + [w]
                rng.shuffle(opts)
                c.execute("INSERT INTO questions(parent_type,parent_id,skill,topic,level,question_text,question_type,"
                          "options,answer,explanation) VALUES('activity',?,?,?,?,?,?,?,?,?)",
                          (aid, "vocabulary", topic, lvl, f"Which word matches this meaning? \"{d}\"", "mcq",
                           json.dumps(opts), w, f"'{w}': {d} Example: {ex}"))

        for t, lvl, *_ in sd.GRAMMAR:
            aid = c.execute("INSERT INTO learning_activities(type,title,level,topic) VALUES('grammar',?,?,?)",
                            (f"Grammar: {t}", lvl, t)).lastrowid
            for q, qt, opts, ans, expl in sd.GRAMMAR_Q[t]:
                c.execute("INSERT INTO questions(parent_type,parent_id,skill,topic,level,question_text,question_type,"
                          "options,answer,explanation) VALUES('activity',?,?,?,?,?,?,?,?,?)",
                          (aid, "grammar", t, lvl, q, qt, json.dumps(opts), ans, expl))

        # object practice activity (questions generated dynamically from the recognised word)
        c.execute("INSERT INTO learning_activities(type,title,level,topic) VALUES('vocabulary',?,?,?)",
                  ("Object vocabulary practice", "A1", "Object practice"))

        asid = c.execute("INSERT INTO assessments(title,assessment_type,level,version) VALUES(?,?,?,?)",
                         ("Vocabulary and Grammar Diagnostic (A1-B1)", "diagnostic", "A1-B1", CONTENT_VERSION)).lastrowid
        for skill, topic, lvl, q, qt, opts, ans, expl in sd.DIAGNOSTIC:
            o = list(opts)
            rng.shuffle(o)
            c.execute("INSERT INTO questions(parent_type,parent_id,skill,topic,level,question_text,question_type,"
                      "options,answer,explanation) VALUES('assessment',?,?,?,?,?,?,?,?,?)",
                      (asid, skill, topic, lvl, q, qt, json.dumps(o), ans, expl))


ARCHETYPES = {   # practice/week, base score, slope per interval, probability
    "steady":    (5.0, 0.72, 0.010, 0.22),
    "improver":  (4.0, 0.42, 0.070, 0.25),
    "irregular": (1.5, 0.52, 0.000, 0.20),
    "decliner":  (1.0, 0.68, -0.050, 0.15),
    "newcomer":  (2.5, 0.32, 0.030, 0.18),
}


def _gen_history(c, rng, student_id, arche, n_attempts, activity_ids, assessment_id, step_weeks=3):
    """Generate plausible assessment + activity history. Used ONLY for demo/synthetic learners."""
    practice, base_mean, slope_mean, _p = ARCHETYPES[arche]
    now = now_utc()
    pr = max(0.3, rng.normal(practice, 0.8))
    ability = float(np.clip(rng.normal(base_mean, 0.08), 0.12, 0.95))
    off = rng.normal(0, 0.06)
    acts = []
    for j in range(n_attempts):
        t_j = now - timedelta(weeks=step_weeks * (n_attempts - j))
        pct = float(np.clip(ability + rng.normal(0, 0.03), 0.05, 1.0))
        v = float(np.clip(pct + off + rng.normal(0, 0.04), 0, 1))
        g = float(np.clip(pct - off + rng.normal(0, 0.04), 0, 1))
        vs, gs = int(round(v * 8)), int(round(g * 8))
        aid = c.execute("INSERT INTO assessment_attempts(assessment_id,student_id,started_at,submitted_at,"
                        "total_score,max_score) VALUES(?,?,?,?,?,16)",
                        (assessment_id, student_id, to_iso(t_j - timedelta(minutes=12)), to_iso(t_j), vs + gs)).lastrowid
        c.execute("INSERT INTO assessment_results(attempt_id,skill,topic,score,max_score) VALUES(?,?,?,?,8)",
                  (aid, "vocabulary", "Overall", vs))
        c.execute("INSERT INTO assessment_results(attempt_id,skill,topic,score,max_score) VALUES(?,?,?,?,8)",
                  (aid, "grammar", "Overall", gs))
        pr_j = max(0.0, rng.normal(pr, 0.7))          # practice during the interval FOLLOWING this attempt
        for _ in range(int(rng.poisson(pr_j * step_weeks))):
            ts = t_j + timedelta(seconds=int(rng.uniform(3600, step_weeks * 7 * 86400 - 3600)))
            apct = float(np.clip(ability + rng.normal(0.05, 0.12), 0, 1))
            acts.append((student_id, int(rng.choice(activity_ids)), to_iso(ts - timedelta(minutes=5)),
                         to_iso(ts), int(round(apct * 5)), 5, CONTENT_VERSION))
        ability = float(np.clip(ability + slope_mean + 0.012 * (pr_j - 3) + rng.normal(0, 0.035), 0.1, 0.98))
    c.executemany("INSERT INTO activity_attempts(student_id,activity_id,started_at,completed_at,score,"
                  "max_score,content_version) VALUES(?,?,?,?,?,?,?)", acts)


def _mk_slot(c, tutor_id, start_utc, minutes=60, status="open"):
    return c.execute("INSERT INTO availability_slots(tutor_id,start_at,end_at,status) VALUES(?,?,?,?)",
                     (tutor_id, to_iso(start_utc), to_iso(start_utc + timedelta(minutes=minutes)), status)).lastrowid


def _local_dt(day_offset, hour):
    base = datetime.now().replace(hour=hour, minute=0, second=0, microsecond=0)
    return local_to_utc(base + timedelta(days=day_offset))


def seed_demo() -> None:
    rng = np.random.default_rng(2026)
    pyr = random.Random(2026)
    now = now_utc()
    joined = to_iso(now - timedelta(weeks=14))
    tutor_hash = auth.hash_password(DEMO_PASSWORDS["tutor"])

    with db.session() as c:
        activity_ids = [r[0] for r in c.execute(
            "SELECT a.id FROM learning_activities a WHERE EXISTS "
            "(SELECT 1 FROM questions q WHERE q.parent_type='activity' AND q.parent_id=a.id)")]
        assessment_id = c.execute("SELECT id FROM assessments LIMIT 1").fetchone()[0]

        c.execute("INSERT INTO users(email,name,password_hash,role,date_joined) VALUES(?,?,?,?,?)",
                  ("admin@lingualearn.demo", "Alex Admin", auth.hash_password(DEMO_PASSWORDS["admin"]), "admin", joined))
        demo_student = c.execute("INSERT INTO users(email,name,password_hash,role,date_joined) VALUES(?,?,?,?,?)",
                                 ("student@lingualearn.demo", "Sam Student",
                                  auth.hash_password(DEMO_PASSWORDS["student"]), "student", joined)).lastrowid
        c.execute("INSERT INTO student_profiles(user_id,cefr_level,goals,preferred_period) VALUES(?,?,?,?)",
                  (demo_student, "A2", "Conversation,Vocabulary", "Evening"))
        _gen_history(c, rng, demo_student, "improver", 3, activity_ids, assessment_id)

        tutor_ids, used = {}, {}
        for name, email, bio, exp, rate, mode, status, specs in sd.TUTORS:
            tid = c.execute("INSERT INTO users(email,name,password_hash,role,date_joined) VALUES(?,?,?,?,?)",
                            (email, name, tutor_hash, "tutor", joined)).lastrowid
            tutor_ids[email] = tid
            c.execute("INSERT INTO tutor_profiles(user_id,bio,experience,approval_status,hourly_rate,teaching_mode)"
                      " VALUES(?,?,?,?,?,?)", (tid, bio, exp, status, rate, mode))
            for skill, bands, desc in specs:
                c.execute("INSERT INTO tutor_specializations(tutor_id,skill,bands,description) VALUES(?,?,?,?)",
                          (tid, skill, bands, desc))
            used[tid] = set()

        t1, t2 = tutor_ids["tutor@lingualearn.demo"], tutor_ids["tutor2@lingualearn.demo"]

        def booking(student, tutor, slot_start, bstatus, slot_status):
            sid = _mk_slot(c, tutor, slot_start, 60, slot_status)
            bid = c.execute("INSERT INTO bookings(student_id,tutor_id,slot_id,status,created_at,status_updated_at)"
                            " VALUES(?,?,?,?,?,?)", (student, tutor, sid, bstatus,
                                                     to_iso(slot_start - timedelta(days=3)),
                                                     to_iso(slot_start - timedelta(days=2)))).lastrowid
            used[tutor].add(slot_start)
            return bid

        past10 = booking(demo_student, t1, now - timedelta(days=10), "completed", "booked")
        c.execute("INSERT INTO lessons(booking_id,status,tutor_notes,follow_up_task) VALUES(?,?,?,?)",
                  (past10, "completed", "Good progress with everyday vocabulary. Needs more practice with past tense questions.",
                   "Complete the 'Grammar: Past simple' activity twice this week."))
        c.execute("INSERT INTO reviews(booking_id,student_id,tutor_id,rating,review_text,created_at) VALUES(?,?,?,?,?,?)",
                  (past10, demo_student, t1, 5, "Very patient and clear. I felt comfortable speaking.",
                   to_iso(now - timedelta(days=9))))
        past2 = booking(demo_student, t1, now - timedelta(days=2), "confirmed", "booked")
        c.execute("INSERT INTO lessons(booking_id) VALUES(?)", (past2,))
        booking(demo_student, t1, _local_dt(2, 19), "requested", "held")
        up = booking(demo_student, t2, _local_dt(4, 16), "confirmed", "booked")
        c.execute("INSERT INTO lessons(booking_id) VALUES(?)", (up,))

        hours = [8, 9, 10, 14, 15, 16, 19, 20]
        for name, email, *_rest, status, _specs in sd.TUTORS:
            tid = tutor_ids[email]
            if status != "approved":
                continue
            placed, tries = 0, 0
            while placed < 12 and tries < 200:
                tries += 1
                start = _local_dt(pyr.randint(1, 14), pyr.choice(hours))
                if any(abs((start - u).total_seconds()) < 3600 for u in used[tid]):
                    continue
                _mk_slot(c, tid, start, 60, "open")
                used[tid].add(start)
                placed += 1

        # synthetic learners (for the data-mining demo ONLY)
        names = list(ARCHETYPES)
        probs = np.array([ARCHETYPES[n][3] for n in names]); probs = probs / probs.sum()
        for i in range(1, 121):
            uid = c.execute("INSERT INTO users(email,name,password_hash,role,is_synthetic,date_joined) VALUES(?,?,?,?,1,?)",
                            (f"learner{i:03d}@synthetic.local", f"Synthetic Learner {i:03d}", "!disabled", "student", joined)).lastrowid
            goals = ",".join(pyr.sample(["Conversation", "Grammar", "Vocabulary", "Exam preparation", "Travel English",
                                         "Business English"], pyr.randint(1, 2)))
            c.execute("INSERT INTO student_profiles(user_id,cefr_level,goals,preferred_period,research_consent)"
                      " VALUES(?,?,?,?,1)", (uid, pyr.choice(["A1", "A2", "B1"]), goals,
                                              pyr.choice(["Morning", "Afternoon", "Evening", "Weekend"])))
            _gen_history(c, rng, uid, str(rng.choice(names, p=probs)), 4, activity_ids, assessment_id)
