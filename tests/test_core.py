"""Unit/integration tests. From the project root:  python -m unittest discover -s tests -v"""
import io
import os
import sys
import tempfile
import unittest
from datetime import timedelta

os.environ["LL_DB_PATH"] = tempfile.mktemp(suffix=".db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import analytics, auth, db, learning, seed, tutoring, vision          # noqa: E402
from utils import now_utc, to_local                                   # noqa: E402

seed.seed_if_needed()
STUDENT = db.fetch_one("SELECT id FROM users WHERE email='student@lingualearn.demo'")["id"]
TUTOR = db.fetch_one("SELECT id FROM users WHERE email='tutor@lingualearn.demo'")["id"]


class AuthTests(unittest.TestCase):
    def test_hash_roundtrip(self):
        h = auth.hash_password("Secret123")
        self.assertTrue(auth.verify_password("Secret123", h))
        self.assertFalse(auth.verify_password("secret123", h))
        self.assertFalse(auth.verify_password("x", "!disabled"))

    def test_register_validation(self):
        self.assertFalse(auth.register("bad", "Name", "Passw0rdX", "student")[0])
        self.assertFalse(auth.register("a@b.co", "Name", "short1", "student")[0])
        self.assertFalse(auth.register("a2@b.co", "Name", "Passw0rdX", "admin")[0])   # no self-service admin
        self.assertTrue(auth.register("new@b.co", "New Person", "Passw0rdX", "student")[0])
        self.assertFalse(auth.register("NEW@b.co", "New Person", "Passw0rdX", "student")[0])

    def test_login_and_lockout(self):
        self.assertIsNotNone(auth.login("tutor3@lingualearn.demo", "Tutor123!")[0])
        for _ in range(5):
            auth.login("tutor3@lingualearn.demo", "wrong")
        self.assertIsNone(auth.login("tutor3@lingualearn.demo", "Tutor123!")[0])       # locked


class LearningTests(unittest.TestCase):
    def test_questions_hide_answers(self):
        qs = learning.get_questions("assessment", learning.latest_assessment()["id"])
        self.assertEqual(len(qs), 16)
        self.assertTrue(all("answer" not in q for q in qs))

    def test_grading_alternatives(self):
        self.assertTrue(learning.is_correct("Doesn\u2019t hurry.", "doesn't hurry|does not hurry"))
        self.assertTrue(learning.is_correct("  MUST   not ", "mustn't|must not"))
        self.assertFalse(learning.is_correct("", "at"))

    def test_attempt_storage(self):
        a = learning.latest_assessment()
        qs = learning.get_questions("assessment", a["id"])
        details, score, mx = learning.grade("assessment", a["id"], {q["id"]: "zzz" for q in qs})
        self.assertEqual((score, mx), (0, 16))
        learning.save_assessment_attempt(STUDENT, a["id"], "2026-01-01T00:00:00", details, score, mx)
        self.assertFalse(learning.assessment_history(STUDENT).empty)
        self.assertTrue(len(learning.weak_topics(STUDENT)) > 0)


class TutoringTests(unittest.TestCase):
    def test_ranking_constraints_and_explanations(self):
        r = tutoring.rank_tutors({"cefr_level": "A2", "goals": ["Conversation"], "preferred_period": "Evening"}, "vocabulary")
        self.assertNotIn("Ethan Brooks", {t["name"] for t in r})       # pending tutors never ranked
        self.assertTrue(all(t["explanation"] and t["slots"] for t in r))
        self.assertAlmostEqual(sum(tutoring.normalise_weights({"goal": 3, "level": 1, "skill": 1, "time": 1}).values()), 1.0)

    def test_booking_flow(self):
        slot = tutoring.approved_tutors()[0]["slots"][0]["id"]
        self.assertTrue(tutoring.request_booking(STUDENT, slot)[0])
        self.assertFalse(tutoring.request_booking(STUDENT, slot)[0])                   # slot now held
        b = db.fetch_one("SELECT id,tutor_id FROM bookings WHERE slot_id=?", (slot,))
        self.assertFalse(tutoring.tutor_decide(b["tutor_id"] + 999, b["id"], True)[0])  # wrong tutor
        self.assertTrue(tutoring.tutor_decide(b["tutor_id"], b["id"], True)[0])
        self.assertTrue(tutoring.tutor_can_view_student(b["tutor_id"], STUDENT))
        self.assertTrue(tutoring.cancel_booking(STUDENT, "student", b["id"])[0])

    def test_slot_overlap_rejected(self):
        start = to_local(now_utc()).replace(tzinfo=None, minute=0, second=0) + timedelta(days=30)
        self.assertTrue(tutoring.add_slot(TUTOR, start, 60)[0])
        self.assertFalse(tutoring.add_slot(TUTOR, start + timedelta(minutes=30), 60)[0])

    def test_unrelated_student_not_visible(self):
        other = db.fetch_one("SELECT id FROM users WHERE is_synthetic=1 LIMIT 1")["id"]
        self.assertFalse(tutoring.tutor_can_view_student(TUTOR, other))

    def test_review_only_after_completion(self):
        row = db.fetch_one("SELECT id FROM bookings WHERE status='confirmed' AND student_id=? LIMIT 1", (STUDENT,))
        self.assertFalse(tutoring.add_review(STUDENT, row["id"], 5, "x")[0])


class AnalyticsTests(unittest.TestCase):
    def test_features_and_leakage_guard(self):
        f = analytics.student_feature_table()
        self.assertGreater(len(f), 100)
        self.assertNotIn("student_id", analytics.CLUSTER_FEATURES)
        self.assertFalse({"delta_next", "target"} & set(analytics.PROGRESS_FEATURES))

    def test_training_and_small_data_guard(self):
        s = analytics.build_progress_samples()
        self.assertTrue(analytics.train_progress_models(s)["ok"])
        self.assertFalse(analytics.train_progress_models(s.head(10))["ok"])

    def test_clustering_and_generate(self):
        f = analytics.student_feature_table()
        self.assertTrue(analytics.cluster_learners(f)["ok"])
        self.assertFalse(analytics.cluster_learners(f.head(5))["ok"])
        out = analytics.generate_progress_records()
        self.assertTrue(out["clustering"] and out["classification"])
        self.assertIsNotNone(analytics.latest_progress_record(STUDENT))


class VisionTests(unittest.TestCase):
    def test_validation(self):
        from PIL import Image
        buf = io.BytesIO(); Image.new("RGB", (50, 40), "red").save(buf, "PNG")
        self.assertIsNotNone(vision.validate_image(buf.getvalue())[0])
        self.assertIsNone(vision.validate_image(b"not an image")[0])
        self.assertIsNone(vision.validate_image(b"")[0])
        buf = io.BytesIO(); Image.new("RGB", (5, 5)).save(buf, "GIF")
        self.assertIsNone(vision.validate_image(buf.getvalue())[0])

    def test_vocab_mapping_and_question(self):
        for c in vision.SUPPORTED_CLASSES:
            self.assertIsNotNone(vision.vocab_for_class(c), c)
        q = vision.build_word_question(vision.vocab_for_class("cell phone"))
        self.assertIn(q["answer"], q["options"])
        self.assertIn("_____", q["text"])

    def test_graceful_without_model(self):
        if vision.load_detector()[0] is None:
            from PIL import Image
            self.assertEqual(vision.detect(Image.new("RGB", (10, 10)))["status"], "model_unavailable")


if __name__ == "__main__":
    unittest.main()
