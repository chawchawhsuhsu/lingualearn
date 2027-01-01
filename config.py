"""Central configuration. Everything can be overridden with environment variables."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
APP_NAME = "LinguaLearn"

# --- storage -------------------------------------------------------------
DB_PATH = Path(os.getenv("LL_DB_PATH", str(BASE_DIR / "data" / "lingualearn.db")))

# --- time policy: everything is STORED in UTC; displayed with this offset -
# Singapore users: set LL_TZ_OFFSET_HOURS=8
TZ_OFFSET_HOURS = int(os.getenv("LL_TZ_OFFSET_HOURS", "0"))

# --- seeding ------------------------------------------------------------
SEED_DEMO = os.getenv("LL_SEED_DEMO", "1") != "0"      # demo accounts + synthetic learners
ADMIN_EMAIL = os.getenv("LL_ADMIN_EMAIL", "")           # used only when SEED_DEMO=0
ADMIN_PASSWORD = os.getenv("LL_ADMIN_PASSWORD", "")
PSEUDO_SALT = os.getenv("LL_PSEUDO_SALT", "lingualearn")

# --- learning domain ------------------------------------------------------
CONTENT_VERSION = "1.0"
CEFR_LEVELS = ["A1", "A2", "B1"]
GOALS = ["Conversation", "Grammar", "Vocabulary", "Exam preparation",
         "Business English", "Travel English"]
PERIODS = ["Morning", "Afternoon", "Evening", "Weekend"]
TEACHING_MODES = ["Online", "In person", "Online or in person"]

# --- computer vision ------------------------------------------------------
MAX_UPLOAD_MB = 5
MAX_IMAGE_PIXELS = 25_000_000
CV_MODEL_NAME = os.getenv("LL_CV_MODEL", "yolov8n.pt")   # COCO-pretrained
CV_MIN_CONF = 0.25          # detector floor (below this nothing is reported)
CV_CONF_THRESHOLD = 0.50    # at/above = confident; between = "uncertain"

# --- recommendation -------------------------------------------------------
DEFAULT_WEIGHTS = {"goal": 0.30, "level": 0.25, "skill": 0.25, "time": 0.20}
RECO_VERSION = "content-based-v1"
MIN_BOOKING_LEAD_HOURS = 1
MIN_CANCEL_NOTICE_HOURS = 2

# --- analytics ------------------------------------------------------------
ANALYTICS_VERSION = "analytics-v1"
PROGRESS_DELTA = 0.05       # +/- change in assessment % that defines the target classes
