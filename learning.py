"""Learning logic: questions, grading (answer keys stay server-side), attempts, progress queries."""
import json
import re
from datetime import timedelta

import pandas as pd

import db
from config import CONTENT_VERSION
from utils import now_iso, now_utc, pct, to_iso


def list_activities(kind=None, level=None):
    sql = ("SELECT a.id,a.type,a.title,a.level,a.topic,"
           "(SELECT COUNT(*) FROM questions q WHERE q.parent_type='activity' AND q.parent_id=a.id) AS n_questions "
           "FROM learning_activities a WHERE a.is_published=1 "
           "AND EXISTS (SELECT 1 FROM questions q WHERE q.parent_type='activity' AND q.parent_id=a.id)")
    params = []
    if kind:
        sql += " AND a.type=?"; params.append(kind)
    if level:
        sql += " AND a.level=?"; params.append(level)
    return db.fetch_all(sql + " ORDER BY a.level, a.type, a.title", params)


def get_activity(activity_id):
    return db.fetch_one("SELECT * FROM learning_activities WHERE id=?", (activity_id,))


def activity_for_topic(topic: str, kind: str):
    return db.fetch_one("SELECT id FROM learning_activities WHERE topic=? AND type=? AND is_published=1", (topic, kind))


def latest_assessment():
    return db.fetch_one("SELECT * FROM assessments WHERE is_published=1 ORDER BY id DESC LIMIT 1")


def get_questions(parent_type: str, parent_id: int) -> list:
    """Questions for display. The answer key is deliberately NOT included."""
    rows = db.fetch_all("SELECT id,skill,topic,level,question_text,question_type,options FROM questions "
                        "WHERE parent_type=? AND parent_id=? ORDER BY id", (parent_type, parent_id))
    return [{"id": r["id"], "skill": r["skill"], "topic": r["topic"], "level": r["level"],
             "text": r["question_text"], "qtype": r["question_type"], "options": json.loads(r["options"])}
            for r in rows]


def normalise(s) -> str:
    s = (s or "").strip().lower().replace("\u2019", "'")
    s = re.sub(r"\s+", " ", s)
    return s.rstrip(".!? ")


def is_correct(response, answer_spec: str) -> bool:
    accepted = [normalise(a) for a in answer_spec.split("|")]
    return normalise(response) in accepted


def grade(parent_type: str, parent_id: int, responses: dict):
    """Returns (details, score, max_score). The answer key is revealed only AFTER submission."""
    rows = db.fetch_all("SELECT * FROM questions WHERE parent_type=? AND parent_id=? ORDER BY id",
                        (parent_type, parent_id))
    details, score = [], 0
    for r in rows:
        resp = responses.get(r["id"]) or ""
        ok = is_correct(resp, r["answer"])
        score += int(ok)
        details.append({"question_id": r["id"], "skill": r["skill"], "topic": r["topic"], "text": r["question_text"],
                        "response": resp, "correct": ok, "answer": r["answer"].split("|")[0],
                        "explanation": r["explanation"]})
    return details, score, len(rows)


def save_activity_attempt(student_id, activity_id, started_at, details, score, max_score) -> int:
    with db.session() as c:
        aid = c.execute("INSERT INTO activity_attempts(student_id,activity_id,started_at,completed_at,score,max_score,"
                        "content_version) VALUES(?,?,?,?,?,?,?)",
                        (student_id, activity_id, started_at, now_iso(), score, max_score, CONTENT_VERSION)).lastrowid
        c.executemany("INSERT INTO attempt_responses(attempt_id,question_id,response,is_correct) VALUES(?,?,?,?)",
                      [(aid, d["question_id"], d["response"], int(d["correct"])) for d in details])
    return aid


def save_assessment_attempt(student_id, assessment_id, started_at, details, score, max_score) -> int:
    agg = {}
    for d in details:
        k = (d["skill"], d["topic"])
        s, m = agg.get(k, (0, 0))
        agg[k] = (s + int(d["correct"]), m + 1)
    with db.session() as c:
        aid = c.execute("INSERT INTO assessment_attempts(assessment_id,student_id,started_at,submitted_at,total_score,"
                        "max_score) VALUES(?,?,?,?,?,?)",
                        (assessment_id, student_id, started_at, now_iso(), score, max_score)).lastrowid
        c.executemany("INSERT INTO assessment_results(attempt_id,skill,topic,score,max_score) VALUES(?,?,?,?,?)",
                      [(aid, sk, tp, s, m) for (sk, tp), (s, m) in agg.items()])
    return aid


def suggest_level(p: float) -> str:
    """Advisory placement only (not a certified CEFR result)."""
    return "A1" if p < 0.40 else ("A2" if p < 0.75 else "B1")


def assessment_history(student_id: int) -> pd.DataFrame:
    rows = db.fetch_all(
        "SELECT a.id, a.submitted_at, a.total_score, a.max_score, "
        "SUM(CASE WHEN r.skill='vocabulary' THEN r.score ELSE 0 END) vs, "
        "SUM(CASE WHEN r.skill='vocabulary' THEN r.max_score ELSE 0 END) vm, "
        "SUM(CASE WHEN r.skill='grammar' THEN r.score ELSE 0 END) gs, "
        "SUM(CASE WHEN r.skill='grammar' THEN r.max_score ELSE 0 END) gm "
        "FROM assessment_attempts a LEFT JOIN assessment_results r ON r.attempt_id=a.id "
        "WHERE a.student_id=? GROUP BY a.id ORDER BY a.submitted_at", (student_id,))
    if not rows:
        return pd.DataFrame(columns=["attempt_id", "date", "Overall %", "Vocabulary %", "Grammar %"])
    out = []
    for r in rows:
        out.append({"attempt_id": r["id"], "date": r["submitted_at"][:10],
                    "Overall %": round(100 * pct(r["total_score"], r["max_score"]), 1),
                    "Vocabulary %": round(100 * pct(r["vs"], r["vm"]), 1) if r["vm"] else None,
                    "Grammar %": round(100 * pct(r["gs"], r["gm"]), 1) if r["gm"] else None})
    return pd.DataFrame(out)


def latest_topic_results(student_id: int) -> pd.DataFrame:
    att = db.fetch_one("SELECT id FROM assessment_attempts WHERE student_id=? ORDER BY submitted_at DESC LIMIT 1",
                       (student_id,))
    if not att:
        return pd.DataFrame(columns=["skill", "topic", "score", "max_score", "pct"])
    df = pd.DataFrame(db.fetch_all("SELECT skill,topic,score,max_score FROM assessment_results WHERE attempt_id=?",
                                   (att["id"],)))
    df["pct"] = df["score"] / df["max_score"]
    return df


def activity_topic_performance(student_id: int) -> pd.DataFrame:
    rows = db.fetch_all("SELECT a.topic, a.type, COUNT(*) n, SUM(t.score) s, SUM(t.max_score) m "
                        "FROM activity_attempts t JOIN learning_activities a ON a.id=t.activity_id "
                        "WHERE t.student_id=? GROUP BY a.topic, a.type", (student_id,))
    if not rows:
        return pd.DataFrame(columns=["topic", "type", "attempts", "pct"])
    return pd.DataFrame([{"topic": r["topic"], "type": r["type"], "attempts": r["n"],
                          "pct": r["s"] / r["m"] if r["m"] else 0} for r in rows])


def weak_topics(student_id: int, n: int = 3) -> list:
    """Topics to practise next: diagnostic topics first, otherwise recent activity performance."""
    df = latest_topic_results(student_id)
    df = df[df["topic"] != "Overall"] if not df.empty else df
    cands = []
    if not df.empty:
        cands = [(r.topic, r.skill, r.pct) for r in df.sort_values("pct").itertuples() if r.pct < 0.75]
    if not cands:
        ap = activity_topic_performance(student_id)
        ap = ap[ap["topic"] != "Object practice"] if not ap.empty else ap
        if not ap.empty:
            cands = [(r.topic, r.type, r.pct) for r in ap.sort_values("pct").itertuples() if r.pct < 0.75]
    out = []
    for topic, skill, p in cands[:n]:
        act = activity_for_topic(topic, skill)
        out.append({"topic": topic, "skill": skill, "pct": p, "activity_id": act["id"] if act else None})
    return out


def skill_need(student_id: int):
    """('vocabulary'|'grammar'|None, vocab_pct, grammar_pct) from the latest diagnostic."""
    h = assessment_history(student_id)
    if h.empty:
        return None, None, None
    last = h.iloc[-1]
    v, g = last["Vocabulary %"], last["Grammar %"]
    if pd.isna(v) or pd.isna(g) or abs(v - g) < 5:
        return None, v, g
    return ("vocabulary" if v < g else "grammar"), v, g


def student_stats(student_id: int) -> dict:
    now = now_utc()
    d30, d7 = to_iso(now - timedelta(days=30)), to_iso(now - timedelta(days=7))
    h = assessment_history(student_id)
    a30 = db.fetch_one("SELECT COUNT(*) n FROM activity_attempts WHERE student_id=? AND completed_at>=?", (student_id, d30))["n"]
    days7 = db.fetch_one("SELECT COUNT(DISTINCT substr(completed_at,1,10)) n FROM activity_attempts "
                         "WHERE student_id=? AND completed_at>=?", (student_id, d7))["n"]
    up = db.fetch_one("SELECT COUNT(*) n FROM bookings b JOIN availability_slots s ON s.id=b.slot_id "
                      "WHERE b.student_id=? AND b.status IN ('requested','confirmed') AND s.start_at>=?",
                      (student_id, to_iso(now)))["n"]
    return {"latest_pct": None if h.empty else h.iloc[-1]["Overall %"],
            "latest_date": None if h.empty else h.iloc[-1]["date"],
            "n_assessments": len(h), "activities_30d": a30, "practice_days_7d": days7, "upcoming": up}


def weekly_activity(student_id: int, weeks: int = 12) -> pd.DataFrame:
    since = to_iso(now_utc() - timedelta(weeks=weeks))
    rows = db.fetch_all("SELECT completed_at, score, max_score FROM activity_attempts "
                        "WHERE student_id=? AND completed_at>=? ORDER BY completed_at", (student_id, since))
    if not rows:
        return pd.DataFrame(columns=["week", "Activities completed", "Average score %"])
    df = pd.DataFrame(rows)
    df["ts"] = pd.to_datetime(df["completed_at"])
    df["p"] = df["score"] / df["max_score"]
    df["week"] = df["ts"].dt.to_period("W").dt.start_time.dt.strftime("%Y-%m-%d")
    g = df.groupby("week").agg(n=("p", "size"), avg=("p", "mean")).reset_index()
    return pd.DataFrame({"week": g["week"], "Activities completed": g["n"],
                         "Average score %": (g["avg"] * 100).round(1)})


def toggle_saved(student_id: int, vocab_id: int) -> bool:
    """Returns True if the word is saved after the call."""
    with db.session() as c:
        if c.execute("SELECT 1 FROM saved_words WHERE student_id=? AND vocab_id=?", (student_id, vocab_id)).fetchone():
            c.execute("DELETE FROM saved_words WHERE student_id=? AND vocab_id=?", (student_id, vocab_id))
            return False
        c.execute("INSERT INTO saved_words(student_id,vocab_id,saved_at) VALUES(?,?,?)", (student_id, vocab_id, now_iso()))
        return True


def saved_ids(student_id: int) -> set:
    return {r["vocab_id"] for r in db.fetch_all("SELECT vocab_id FROM saved_words WHERE student_id=?", (student_id,))}
