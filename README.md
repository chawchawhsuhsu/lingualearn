# LinguaLearn – Streamlit implementation

An English-learning platform (A1–B1) that implements the *LinguaLearn Project Blueprint*:
learning + diagnostic assessment, object-recognition vocabulary practice, tutor marketplace with
explainable recommendations, and a data-mining lab (clustering + progress classifier).
Everything is pre-seeded, so it runs immediately.

## Run in 3 commands

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

First start creates `data/lingualearn.db` and seeds content (a few seconds). No other setup.

## Demo accounts

| Role | Email | Password |
|---|---|---|
| Student | `student@lingualearn.demo` | `Student123!` |
| Tutor | `tutor@lingualearn.demo` | `Tutor123!` |
| Admin | `admin@lingualearn.demo` | `Admin123!` |

Tutors 2–10 (`tutor2@…` … `tutor10@lingualearn.demo`) use the tutor password; tutors 9–10 are *pending* so you can try approvals.

## What is included (blueprint → code)

| Blueprint | Where |
|---|---|
| Accounts, roles, hashing, lockout (FR-01/02) | `auth.py`, role re-read from DB on every run in `app.py` |
| Student profile, goals, level (FR-03) | `views/student.py::profile` |
| Vocabulary (48 words) + grammar (11 topics) + 19 activities, 108 questions (FR-08/09) | `seed_data.py`, `views/student.py` |
| Diagnostic + stored history (FR-10) | `learning.py`, `views/student.py::diagnostic/progress` |
| Object recognition → vocabulary card → quiz → logs, no image kept (FR-11/12/13) | `vision.py`, `views/student.py::object_practice` |
| Learner clustering, progress classifier, model runs (FR-14) | `analytics.py`, Admin → Analytics lab |
| Explainable tutor ranking with configurable weights (FR-15) | `tutoring.py`, Admin → Analytics lab → C |
| Tutor profile / availability / bookings / lesson notes / reviews (FR-04–07) | `views/tutor.py`, `tutoring.py` |
| Admin moderation, content, aggregate metrics, issues (FR-17) | `views/admin.py` |
| Privacy, consent, advisory wording | consent gate on camera page, Help & privacy |
| Tests (§13) | `tests/test_core.py` (17 tests) |

Rules enforced in code: answer keys never sent before submission; booking/slot overlap checks;
tutors only see progress for students with a confirmed/completed lesson; only approved tutors with open
slots are ranked; leakage guard + learner-level train/test split in the classifier; classifier refuses to
train on too little data.

## Live object detection (optional)

The app works without it (manual word picker + all other features). To enable camera/upload detection:

```bash
pip install -r requirements-cv.txt      # installs ultralytics + PyTorch (large)
```

The first run downloads the COCO-pretrained `yolov8n.pt` weights (needs internet). All 8 blueprint classes
(book, bottle, chair, cell phone, laptop, cup, backpack, clock) exist in COCO. Check Admin → Analytics lab →
System status for coverage. Ultralytics is AGPL-3.0 – verify licensing before commercial use (the blueprint flags this too).

## Configuration (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `LL_DB_PATH` | `data/lingualearn.db` | SQLite file location |
| `LL_TZ_OFFSET_HOURS` | `0` | Display offset from UTC (Singapore: `8`). Storage is always UTC |
| `LL_SEED_DEMO` | `1` | `0` = no demo accounts / synthetic learners |
| `LL_ADMIN_EMAIL`, `LL_ADMIN_PASSWORD` | – | Creates the first admin when `LL_SEED_DEMO=0` |
| `LL_CV_MODEL` | `yolov8n.pt` | Detector weights |
| `LL_PSEUDO_SALT` | `lingualearn` | Salt for pseudonymous learner keys |

## Deployment

**Docker**: `docker build -t lingualearn . && docker run -p 8501:8501 -v ll_data:/app/data lingualearn`

**Streamlit Community Cloud**: push this folder to GitHub, set `app.py` as the entry point. The filesystem
there is ephemeral, so the SQLite data resets on restart – use a VPS/Docker volume for persistent data.

**Before real users**: set `LL_SEED_DEMO=0` + admin env vars, serve behind HTTPS, back up `data/`, and obtain
ethics approval/consent for any real participants (blueprint §12).

## Important honesty notes

- The database ships with **synthetic learners** (`Synthetic Learner NNN`, 120 of them) so clustering and the
  classifier have something to run on. Their results prove the pipeline works – **not** anything about real learners.
  The analytics page says so and lets you exclude them. The classifier is only modestly better than the baseline on this
  noisy data, and the page warns when that happens.
- SQLite replaces PostgreSQL and Streamlit replaces React + Django REST for a zero-setup, single-process deployment.
  The schema follows blueprint §7; to scale out, move `db.py` to PostgreSQL.
- Diagnostic placements, cluster groups and outlooks are advisory, not certified CEFR results.

## Tests

```bash
python -m unittest discover -s tests -v
```
