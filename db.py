"""SQLite persistence layer (zero-setup stand-in for the blueprint's PostgreSQL schema).

The table design follows section 7 of the blueprint. Swapping to PostgreSQL later means
replacing this module's connect()/helpers; the rest of the app only uses the helpers below.
"""
import contextlib
import json
import sqlite3

from config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT NOT NULL UNIQUE COLLATE NOCASE,
  name TEXT NOT NULL,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('student','tutor','admin')),
  is_active INTEGER NOT NULL DEFAULT 1,
  is_synthetic INTEGER NOT NULL DEFAULT 0,
  date_joined TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS student_profiles(
  user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  cefr_level TEXT NOT NULL DEFAULT 'A1',
  goals TEXT NOT NULL DEFAULT '',
  preferred_period TEXT NOT NULL DEFAULT '',
  camera_consent INTEGER NOT NULL DEFAULT 0,
  research_consent INTEGER NOT NULL DEFAULT 0);

CREATE TABLE IF NOT EXISTS tutor_profiles(
  user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  bio TEXT NOT NULL DEFAULT '',
  experience TEXT NOT NULL DEFAULT '',
  approval_status TEXT NOT NULL DEFAULT 'pending' CHECK(approval_status IN ('pending','approved','rejected')),
  hourly_rate REAL NOT NULL DEFAULT 0,
  teaching_mode TEXT NOT NULL DEFAULT 'Online',
  decision_note TEXT NOT NULL DEFAULT '');

CREATE TABLE IF NOT EXISTS tutor_specializations(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  tutor_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  skill TEXT NOT NULL,
  bands TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '');

CREATE TABLE IF NOT EXISTS availability_slots(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  tutor_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  start_at TEXT NOT NULL,
  end_at TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','held','booked','cancelled')));

CREATE TABLE IF NOT EXISTS bookings(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  student_id INTEGER NOT NULL REFERENCES users(id),
  tutor_id INTEGER NOT NULL REFERENCES users(id),
  slot_id INTEGER NOT NULL REFERENCES availability_slots(id),
  status TEXT NOT NULL CHECK(status IN ('requested','confirmed','declined','cancelled','completed')),
  created_at TEXT NOT NULL,
  status_updated_at TEXT NOT NULL,
  cancel_reason TEXT NOT NULL DEFAULT '');

CREATE TABLE IF NOT EXISTS lessons(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  booking_id INTEGER NOT NULL UNIQUE REFERENCES bookings(id),
  status TEXT NOT NULL DEFAULT 'scheduled',
  tutor_notes TEXT NOT NULL DEFAULT '',
  follow_up_task TEXT NOT NULL DEFAULT '');

CREATE TABLE IF NOT EXISTS reviews(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  booking_id INTEGER NOT NULL UNIQUE REFERENCES bookings(id),
  student_id INTEGER NOT NULL REFERENCES users(id),
  tutor_id INTEGER NOT NULL REFERENCES users(id),
  rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
  review_text TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS vocabulary_items(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  word TEXT NOT NULL UNIQUE COLLATE NOCASE,
  definition TEXT NOT NULL,
  example_sentence TEXT NOT NULL,
  level TEXT NOT NULL,
  topic TEXT NOT NULL,
  object_class TEXT NOT NULL DEFAULT '',
  is_published INTEGER NOT NULL DEFAULT 1);

CREATE TABLE IF NOT EXISTS grammar_topics(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL UNIQUE,
  explanation TEXT NOT NULL,
  examples TEXT NOT NULL DEFAULT '',
  level TEXT NOT NULL,
  category TEXT NOT NULL DEFAULT '',
  is_published INTEGER NOT NULL DEFAULT 1);

CREATE TABLE IF NOT EXISTS learning_activities(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  type TEXT NOT NULL CHECK(type IN ('vocabulary','grammar')),
  title TEXT NOT NULL UNIQUE,
  level TEXT NOT NULL,
  topic TEXT NOT NULL,
  is_published INTEGER NOT NULL DEFAULT 1);

CREATE TABLE IF NOT EXISTS assessments(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL UNIQUE,
  assessment_type TEXT NOT NULL DEFAULT 'diagnostic',
  level TEXT NOT NULL DEFAULT 'A1-B1',
  version TEXT NOT NULL DEFAULT '1.0',
  is_published INTEGER NOT NULL DEFAULT 1);

CREATE TABLE IF NOT EXISTS questions(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  parent_type TEXT NOT NULL CHECK(parent_type IN ('activity','assessment')),
  parent_id INTEGER NOT NULL,
  skill TEXT NOT NULL CHECK(skill IN ('vocabulary','grammar')),
  topic TEXT NOT NULL,
  level TEXT NOT NULL,
  question_text TEXT NOT NULL,
  question_type TEXT NOT NULL CHECK(question_type IN ('mcq','fill')),
  options TEXT NOT NULL DEFAULT '[]',
  answer TEXT NOT NULL,
  explanation TEXT NOT NULL DEFAULT '');

CREATE TABLE IF NOT EXISTS activity_attempts(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  student_id INTEGER NOT NULL REFERENCES users(id),
  activity_id INTEGER NOT NULL REFERENCES learning_activities(id),
  started_at TEXT NOT NULL,
  completed_at TEXT NOT NULL,
  score INTEGER NOT NULL,
  max_score INTEGER NOT NULL,
  content_version TEXT NOT NULL DEFAULT '1.0');

CREATE TABLE IF NOT EXISTS attempt_responses(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  attempt_id INTEGER NOT NULL REFERENCES activity_attempts(id) ON DELETE CASCADE,
  question_id INTEGER NOT NULL,
  response TEXT NOT NULL,
  is_correct INTEGER NOT NULL);

CREATE TABLE IF NOT EXISTS assessment_attempts(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  assessment_id INTEGER NOT NULL REFERENCES assessments(id),
  student_id INTEGER NOT NULL REFERENCES users(id),
  started_at TEXT NOT NULL,
  submitted_at TEXT NOT NULL,
  total_score INTEGER NOT NULL,
  max_score INTEGER NOT NULL);

CREATE TABLE IF NOT EXISTS assessment_results(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  attempt_id INTEGER NOT NULL REFERENCES assessment_attempts(id) ON DELETE CASCADE,
  skill TEXT NOT NULL,
  topic TEXT NOT NULL,
  score INTEGER NOT NULL,
  max_score INTEGER NOT NULL);

CREATE TABLE IF NOT EXISTS saved_words(
  student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  vocab_id INTEGER NOT NULL REFERENCES vocabulary_items(id) ON DELETE CASCADE,
  saved_at TEXT NOT NULL,
  PRIMARY KEY(student_id, vocab_id));

CREATE TABLE IF NOT EXISTS recognition_logs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  student_id INTEGER NOT NULL REFERENCES users(id),
  predicted_class TEXT NOT NULL,
  confidence REAL,
  model_version TEXT NOT NULL,
  timestamp TEXT NOT NULL,
  activity_outcome TEXT NOT NULL DEFAULT 'not_attempted',
  retry_count INTEGER NOT NULL DEFAULT 0);

CREATE TABLE IF NOT EXISTS model_runs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  task TEXT NOT NULL,
  model_name TEXT NOT NULL,
  version TEXT NOT NULL,
  training_window TEXT NOT NULL DEFAULT '',
  n_samples INTEGER NOT NULL DEFAULT 0,
  metrics TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS progress_records(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  student_id INTEGER NOT NULL REFERENCES users(id),
  period TEXT NOT NULL,
  metrics TEXT NOT NULL DEFAULT '{}',
  cluster_label TEXT NOT NULL DEFAULT '',
  predicted_category TEXT NOT NULL DEFAULT '',
  probabilities TEXT NOT NULL DEFAULT '{}',
  model_run_id INTEGER,
  generated_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS recommendations(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  student_id INTEGER NOT NULL REFERENCES users(id),
  tutor_id INTEGER NOT NULL REFERENCES users(id),
  score REAL NOT NULL,
  reasons TEXT NOT NULL DEFAULT '',
  algorithm_version TEXT NOT NULL,
  generated_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS issue_reports(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  reporter_id INTEGER NOT NULL REFERENCES users(id),
  category TEXT NOT NULL,
  description TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'open',
  created_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS login_attempts(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT NOT NULL,
  attempted_at TEXT NOT NULL,
  success INTEGER NOT NULL);

CREATE TABLE IF NOT EXISTS conversations(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT,
  is_group INTEGER NOT NULL DEFAULT 0,
  created_by INTEGER NOT NULL REFERENCES users(id),
  created_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS conversation_members(
  conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  last_read_message_id INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(conversation_id, user_id));

CREATE TABLE IF NOT EXISTS messages(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
  sender_id INTEGER NOT NULL REFERENCES users(id),
  body TEXT NOT NULL,
  created_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS notifications(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  recipient_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  actor_id INTEGER REFERENCES users(id),
  kind TEXT NOT NULL DEFAULT 'system',
  title TEXT NOT NULL,
  body TEXT NOT NULL,
  ref_conversation_id INTEGER,
  is_read INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS advisor_messages(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  sender_role TEXT NOT NULL CHECK(sender_role IN ('user','assistant')),
  message_text TEXT NOT NULL,
  context_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS settings(
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL);

CREATE INDEX IF NOT EXISTS ix_act_attempt_student ON activity_attempts(student_id, completed_at);
CREATE INDEX IF NOT EXISTS ix_assess_attempt_student ON assessment_attempts(student_id, submitted_at);
CREATE INDEX IF NOT EXISTS ix_slots_tutor ON availability_slots(tutor_id, start_at, status);
CREATE INDEX IF NOT EXISTS ix_bookings_student ON bookings(student_id);
CREATE INDEX IF NOT EXISTS ix_bookings_tutor ON bookings(tutor_id);
CREATE INDEX IF NOT EXISTS ix_questions_parent ON questions(parent_type, parent_id);
CREATE INDEX IF NOT EXISTS ix_reclog_student ON recognition_logs(student_id, timestamp);
CREATE INDEX IF NOT EXISTS ix_conv_members_user ON conversation_members(user_id);
CREATE INDEX IF NOT EXISTS ix_messages_conv ON messages(conversation_id, id);
CREATE INDEX IF NOT EXISTS ix_notifications_recipient ON notifications(recipient_id, is_read, id);
CREATE INDEX IF NOT EXISTS ix_advisor_user ON advisor_messages(user_id, id);
"""


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        conn.execute("PRAGMA journal_mode=WAL")
    except sqlite3.DatabaseError:
        pass
    return conn


@contextlib.contextmanager
def session():
    """Transactional connection: commits on success, rolls back on error."""
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    conn = connect()
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()


def fetch_all(sql: str, params=()) -> list:
    with session() as c:
        return [dict(r) for r in c.execute(sql, params).fetchall()]


def fetch_one(sql: str, params=()):
    with session() as c:
        r = c.execute(sql, params).fetchone()
        return dict(r) if r else None


def execute(sql: str, params=()) -> int:
    with session() as c:
        return c.execute(sql, params).lastrowid


def get_setting(key: str, default=None):
    r = fetch_one("SELECT value FROM settings WHERE key=?", (key,))
    if not r:
        return default
    try:
        return json.loads(r["value"])
    except ValueError:
        return default


def set_setting(key: str, value) -> None:
    execute(
        "INSERT INTO settings(key,value) VALUES(?,?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, json.dumps(value)),
    )
