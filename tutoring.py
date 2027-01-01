"""Tutor marketplace: transparent content-based ranking, availability and booking rules."""
from datetime import datetime, timedelta

import db
import learning
from config import (CEFR_LEVELS, DEFAULT_WEIGHTS, MIN_BOOKING_LEAD_HOURS, MIN_CANCEL_NOTICE_HOURS, RECO_VERSION)
from utils import (fmt_local, local_to_utc, now_iso, now_utc, parse_iso, slot_periods, split_csv, to_iso, tz_label)


# ============================================================ ranking
def normalise_weights(w: dict) -> dict:
    w = {k: max(0.0, float(w.get(k, 0))) for k in DEFAULT_WEIGHTS}
    total = sum(w.values())
    return {k: v / total for k, v in w.items()} if total > 0 else dict(DEFAULT_WEIGHTS)


def get_weights() -> dict:
    return normalise_weights(db.get_setting("reco_weights", DEFAULT_WEIGHTS))


def approved_tutors(only_with_open_slots=True) -> list:
    """Hard constraints: approved + active (+ at least one bookable open slot)."""
    cutoff = to_iso(now_utc() + timedelta(hours=MIN_BOOKING_LEAD_HOURS))
    tutors = db.fetch_all(
        "SELECT u.id,u.name,tp.bio,tp.experience,tp.hourly_rate,tp.teaching_mode,"
        "(SELECT AVG(rating) FROM reviews r WHERE r.tutor_id=u.id) AS avg_rating,"
        "(SELECT COUNT(*) FROM reviews r WHERE r.tutor_id=u.id) AS n_reviews "
        "FROM users u JOIN tutor_profiles tp ON tp.user_id=u.id "
        "WHERE u.role='tutor' AND u.is_active=1 AND tp.approval_status='approved' ORDER BY u.name")
    out = []
    for t in tutors:
        t["specs"] = db.fetch_all("SELECT skill,bands,description FROM tutor_specializations WHERE tutor_id=?", (t["id"],))
        t["slots"] = db.fetch_all("SELECT id,start_at,end_at FROM availability_slots WHERE tutor_id=? AND status='open' "
                                  "AND start_at>=? ORDER BY start_at", (t["id"], cutoff))
        if only_with_open_slots and not t["slots"]:
            continue
        out.append(t)
    return out


def score_tutor(profile: dict, need, tutor: dict, weights: dict) -> dict:
    """profile: cefr_level, goals(list), preferred_period. need: 'vocabulary'|'grammar'|None."""
    skills = {s["skill"] for s in tutor["specs"]}
    bands = {b for s in tutor["specs"] for b in split_csv(s["bands"])}
    goals = [g for g in profile.get("goals", []) if g]
    matched_goals = [g for g in goals if g in skills]
    goal = (len(matched_goals) / len(goals)) if goals else 0.5

    cefr = profile.get("cefr_level", "A1")
    if cefr in bands:
        level = 1.0
    elif any(abs(CEFR_LEVELS.index(b) - CEFR_LEVELS.index(cefr)) == 1 for b in bands if b in CEFR_LEVELS):
        level = 0.5
    else:
        level = 0.0

    if need in ("vocabulary", "grammar"):
        skill = 1.0 if need.capitalize() in skills else 0.0
    else:
        skill = 0.5

    period = profile.get("preferred_period") or ""
    n_match = (sum(1 for s in tutor["slots"] if period in slot_periods(s["start_at"])) if period
               else len(tutor["slots"]))
    time_m = min(1.0, n_match / 3)

    comps = {"goal": goal, "level": level, "skill": skill, "time": time_m}
    total = sum(weights[k] * comps[k] for k in comps)

    reasons = []
    if level == 1.0:
        reasons.append(f"teaches {cefr} learners")
    elif level == 0.5:
        reasons.append("teaches a neighbouring level")
    if matched_goals:
        reasons.append("covers your goal" + ("s " if len(matched_goals) > 1 else " ") + ", ".join(matched_goals))
    if need and skill == 1.0:
        reasons.append(f"offers {need} support (your latest diagnostic gap)")
    if n_match:
        reasons.append(f"{n_match} open slot(s)" + (f" in your preferred {period.lower()} time" if period else ""))
    return {"score": total, "components": comps, "reasons": reasons or ["partial profile match"]}


def rank_tutors(profile: dict, need, weights=None) -> list:
    weights = normalise_weights(weights or get_weights())
    ranked = []
    for t in approved_tutors():
        r = score_tutor(profile, need, t, weights)
        t = dict(t, **r)
        t["explanation"] = "Matches: " + "; ".join(r["reasons"]) + "."
        ranked.append(t)
    ranked.sort(key=lambda x: (-x["score"], -(x["avg_rating"] or 0), x["name"]))
    return ranked


def student_profile(student_id: int) -> dict:
    p = db.fetch_one("SELECT * FROM student_profiles WHERE user_id=?", (student_id,)) or {}
    return {"cefr_level": p.get("cefr_level", "A1"), "goals": split_csv(p.get("goals", "")),
            "preferred_period": p.get("preferred_period", "")}


def recommend_for_student(student_id: int, top: int = None, save: bool = False) -> list:
    need, _, _ = learning.skill_need(student_id)
    ranked = rank_tutors(student_profile(student_id), need)
    if save and ranked:
        with db.session() as c:
            now = now_iso()
            c.executemany("INSERT INTO recommendations(student_id,tutor_id,score,reasons,algorithm_version,generated_at)"
                          " VALUES(?,?,?,?,?,?)",
                          [(student_id, t["id"], round(t["score"], 4), t["explanation"], RECO_VERSION, now)
                           for t in ranked[:5]])
    return ranked[:top] if top else ranked


# ============================================================ availability
def add_slot(tutor_id: int, start_local: datetime, minutes: int):
    if minutes not in (30, 45, 60, 90):
        return False, "Choose a valid duration."
    start = local_to_utc(start_local)
    end = start + timedelta(minutes=minutes)
    if start < now_utc() + timedelta(hours=MIN_BOOKING_LEAD_HOURS):
        return False, f"Slots must start at least {MIN_BOOKING_LEAD_HOURS} hour(s) from now."
    s, e = to_iso(start), to_iso(end)
    with db.session() as c:
        c.execute("BEGIN IMMEDIATE")
        clash = c.execute("SELECT 1 FROM availability_slots WHERE tutor_id=? AND status IN ('open','held','booked') "
                          "AND start_at<? AND end_at>?", (tutor_id, e, s)).fetchone()
        if clash:
            return False, "This slot overlaps one of your existing slots."
        c.execute("INSERT INTO availability_slots(tutor_id,start_at,end_at) VALUES(?,?,?)", (tutor_id, s, e))
    return True, "Slot added."


def remove_open_slot(tutor_id: int, slot_id: int):
    with db.session() as c:
        n = c.execute("UPDATE availability_slots SET status='cancelled' WHERE id=? AND tutor_id=? AND status='open'",
                      (slot_id, tutor_id)).rowcount
    return (True, "Slot removed.") if n else (False, "Only your own open slots can be removed.")


# ============================================================ bookings
def request_booking(student_id: int, slot_id: int):
    now = now_utc()
    with db.session() as c:
        c.execute("BEGIN IMMEDIATE")
        slot = c.execute("SELECT s.*, tp.approval_status, u.is_active FROM availability_slots s "
                         "JOIN users u ON u.id=s.tutor_id JOIN tutor_profiles tp ON tp.user_id=s.tutor_id "
                         "WHERE s.id=?", (slot_id,)).fetchone()
        if not slot or slot["status"] != "open":
            return False, "Sorry, this slot is no longer available."
        if slot["approval_status"] != "approved" or not slot["is_active"]:
            return False, "This tutor is not available for booking."
        if parse_iso(slot["start_at"]) < now + timedelta(hours=MIN_BOOKING_LEAD_HOURS):
            return False, "This slot starts too soon to book."
        clash = c.execute("SELECT 1 FROM bookings b JOIN availability_slots s ON s.id=b.slot_id "
                          "WHERE b.student_id=? AND b.status IN ('requested','confirmed') "
                          "AND s.start_at<? AND s.end_at>?", (student_id, slot["end_at"], slot["start_at"])).fetchone()
        if clash:
            return False, "You already have a lesson request at an overlapping time."
        c.execute("INSERT INTO bookings(student_id,tutor_id,slot_id,status,created_at,status_updated_at) "
                  "VALUES(?,?,?,'requested',?,?)", (student_id, slot["tutor_id"], slot_id, now_iso(), now_iso()))
        c.execute("UPDATE availability_slots SET status='held' WHERE id=?", (slot_id,))
    return True, "Booking requested. The tutor will confirm shortly."


def _get_booking(c, booking_id):
    return c.execute("SELECT b.*, s.start_at, s.end_at FROM bookings b JOIN availability_slots s ON s.id=b.slot_id "
                     "WHERE b.id=?", (booking_id,)).fetchone()


def tutor_decide(tutor_id: int, booking_id: int, accept: bool):
    with db.session() as c:
        c.execute("BEGIN IMMEDIATE")
        b = _get_booking(c, booking_id)
        if not b or b["tutor_id"] != tutor_id or b["status"] != "requested":
            return False, "This request can no longer be changed."
        if accept:
            clash = c.execute("SELECT 1 FROM bookings x JOIN availability_slots s ON s.id=x.slot_id "
                              "WHERE x.tutor_id=? AND x.status='confirmed' AND x.id!=? AND s.start_at<? AND s.end_at>?",
                              (tutor_id, booking_id, b["end_at"], b["start_at"])).fetchone()
            if clash:
                return False, "You already have a confirmed lesson that overlaps this time."
            c.execute("UPDATE bookings SET status='confirmed', status_updated_at=? WHERE id=?", (now_iso(), booking_id))
            c.execute("UPDATE availability_slots SET status='booked' WHERE id=?", (b["slot_id"],))
            c.execute("INSERT OR IGNORE INTO lessons(booking_id) VALUES(?)", (booking_id,))
            return True, "Booking confirmed."
        c.execute("UPDATE bookings SET status='declined', status_updated_at=? WHERE id=?", (now_iso(), booking_id))
        c.execute("UPDATE availability_slots SET status='open' WHERE id=?", (b["slot_id"],))
        return True, "Request declined; the slot is open again."


def cancel_booking(user_id: int, role: str, booking_id: int, reason: str = ""):
    with db.session() as c:
        c.execute("BEGIN IMMEDIATE")
        b = _get_booking(c, booking_id)
        if not b or b["status"] not in ("requested", "confirmed"):
            return False, "This booking cannot be cancelled."
        if (role == "student" and b["student_id"] != user_id) or (role == "tutor" and b["tutor_id"] != user_id):
            return False, "You are not allowed to cancel this booking."
        if role == "student" and b["status"] == "confirmed":
            if parse_iso(b["start_at"]) < now_utc() + timedelta(hours=MIN_CANCEL_NOTICE_HOURS):
                return False, f"Confirmed lessons can only be cancelled at least {MIN_CANCEL_NOTICE_HOURS} hours in advance."
        c.execute("UPDATE bookings SET status='cancelled', status_updated_at=?, cancel_reason=? WHERE id=?",
                  (now_iso(), (reason or "")[:300], booking_id))
        future = parse_iso(b["start_at"]) > now_utc()
        c.execute("UPDATE availability_slots SET status=? WHERE id=?", ("open" if future else "cancelled", b["slot_id"]))
        c.execute("UPDATE lessons SET status='cancelled' WHERE booking_id=?", (booking_id,))
    return True, "Booking cancelled."


def complete_booking(tutor_id: int, booking_id: int):
    with db.session() as c:
        b = _get_booking(c, booking_id)
        if not b or b["tutor_id"] != tutor_id or b["status"] != "confirmed":
            return False, "Only your confirmed lessons can be completed."
        if parse_iso(b["start_at"]) > now_utc():
            return False, "A lesson can be marked complete once it has started."
        c.execute("UPDATE bookings SET status='completed', status_updated_at=? WHERE id=?", (now_iso(), booking_id))
        c.execute("UPDATE lessons SET status='completed' WHERE booking_id=?", (booking_id,))
    return True, "Lesson marked as completed."


def save_lesson_notes(tutor_id: int, booking_id: int, notes: str, task: str):
    with db.session() as c:
        b = _get_booking(c, booking_id)
        if not b or b["tutor_id"] != tutor_id or b["status"] not in ("confirmed", "completed"):
            return False, "You can only add notes to your confirmed or completed lessons."
        c.execute("INSERT OR IGNORE INTO lessons(booking_id) VALUES(?)", (booking_id,))
        c.execute("UPDATE lessons SET tutor_notes=?, follow_up_task=? WHERE booking_id=?",
                  ((notes or "")[:2000], (task or "")[:500], booking_id))
    return True, "Lesson notes saved."


def add_review(student_id: int, booking_id: int, rating: int, text: str):
    with db.session() as c:
        c.execute("BEGIN IMMEDIATE")
        b = c.execute("SELECT * FROM bookings WHERE id=?", (booking_id,)).fetchone()
        if not b or b["student_id"] != student_id or b["status"] != "completed":
            return False, "You can only review your own completed lessons."
        if c.execute("SELECT 1 FROM reviews WHERE booking_id=?", (booking_id,)).fetchone():
            return False, "You have already reviewed this lesson."
        if not 1 <= int(rating) <= 5:
            return False, "Rating must be between 1 and 5."
        c.execute("INSERT INTO reviews(booking_id,student_id,tutor_id,rating,review_text,created_at) VALUES(?,?,?,?,?,?)",
                  (booking_id, student_id, b["tutor_id"], int(rating), (text or "")[:500], now_iso()))
    return True, "Thank you for your feedback."


def bookings_for(user_id: int, role: str) -> list:
    col = "student_id" if role == "student" else "tutor_id"
    other = "tutor_id" if role == "student" else "student_id"
    return db.fetch_all(
        f"SELECT b.id,b.status,b.cancel_reason,b.{other} AS other_id,u.name AS other_name,s.start_at,s.end_at,"
        "l.tutor_notes,l.follow_up_task,(SELECT rating FROM reviews r WHERE r.booking_id=b.id) AS rating "
        f"FROM bookings b JOIN availability_slots s ON s.id=b.slot_id JOIN users u ON u.id=b.{other} "
        f"LEFT JOIN lessons l ON l.booking_id=b.id WHERE b.{col}=? ORDER BY s.start_at DESC", (user_id,))


def tutor_can_view_student(tutor_id: int, student_id: int) -> bool:
    """Object-level authorisation: only students with a confirmed/completed lesson with this tutor."""
    return bool(db.fetch_one("SELECT 1 FROM bookings WHERE tutor_id=? AND student_id=? AND status IN ('confirmed','completed')",
                             (tutor_id, student_id)))


def describe_slot(s: dict) -> str:
    return f"{fmt_local(s['start_at'])} ({tz_label()})"
