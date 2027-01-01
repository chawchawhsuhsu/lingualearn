"""Computer-vision module: validated image decode -> YOLO inference -> supported vocabulary classes.

Privacy: images are processed in memory only. Nothing but class/confidence metadata is stored.
If Ultralytics is not installed (or weights cannot be loaded) the rest of the app keeps working and
students use the manual word picker (blueprint section 9.5).
"""
import io
import re
import time
from functools import lru_cache

import db
from config import (CV_CONF_THRESHOLD, CV_MIN_CONF, CV_MODEL_NAME, MAX_IMAGE_PIXELS, MAX_UPLOAD_MB)
from utils import now_iso

SUPPORTED_CLASSES = ["book", "bottle", "chair", "cell phone", "laptop", "cup", "backpack", "clock"]
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


@lru_cache(maxsize=1)
def load_detector():
    """Returns (model|None, message). Cached; call load_detector.cache_clear() to retry."""
    try:
        from ultralytics import YOLO
    except Exception:
        return None, "Ultralytics is not installed. Run: pip install -r requirements-cv.txt"
    try:
        return YOLO(CV_MODEL_NAME), ""
    except Exception as e:  # missing weights / offline
        return None, f"Could not load detector '{CV_MODEL_NAME}': {e}"


def model_version() -> str:
    try:
        import ultralytics
        return f"{CV_MODEL_NAME} (ultralytics {ultralytics.__version__})"
    except Exception:
        return CV_MODEL_NAME


def class_coverage(model) -> dict:
    names = set(model.names.values()) if model is not None else set()
    return {"supported": [c for c in SUPPORTED_CLASSES if c in names],
            "missing": [c for c in SUPPORTED_CLASSES if c not in names]}


def validate_image(data: bytes):
    """Validate by CONTENT (not filename). Returns (PIL.Image RGB | None, error | None)."""
    from PIL import Image, ImageOps, UnidentifiedImageError
    if not data:
        return None, "The file is empty."
    if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
        return None, f"The image is larger than {MAX_UPLOAD_MB} MB."
    try:
        probe = Image.open(io.BytesIO(data))
        fmt = probe.format
        probe.verify()
        if fmt not in ALLOWED_FORMATS:
            return None, "Unsupported image type. Please use JPEG, PNG or WebP."
        img = Image.open(io.BytesIO(data))
        if img.width * img.height > MAX_IMAGE_PIXELS:
            return None, "The image dimensions are too large."
        img = ImageOps.exif_transpose(img).convert("RGB")
        img.thumbnail((1024, 1024))
        return img, None
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        return None, "This file is not a valid image."


def detect(img, conf_min: float = CV_MIN_CONF) -> dict:
    """Run detection. Returns dict(status, detections, inference_ms, model_version, message)."""
    model, msg = load_detector()
    if model is None:
        return {"status": "model_unavailable", "detections": [], "message": msg,
                "inference_ms": 0, "model_version": "manual-selection"}
    t0 = time.perf_counter()
    try:
        res = model(img, conf=conf_min, verbose=False)[0]
    except Exception as e:
        return {"status": "error", "detections": [], "message": f"Detection failed: {e}",
                "inference_ms": 0, "model_version": model_version()}
    ms = int((time.perf_counter() - t0) * 1000)
    dets, other = [], 0
    for b in res.boxes:
        label = model.names[int(b.cls[0])]
        if label not in SUPPORTED_CLASSES:
            other += 1
            continue
        dets.append({"class_label": label, "confidence": round(float(b.conf[0]), 3),
                     "box": [round(float(x), 1) for x in b.xyxy[0].tolist()]})
    dets.sort(key=lambda d: -d["confidence"])
    return {"status": "ok" if dets else "none_supported", "detections": dets, "inference_ms": ms,
            "model_version": model_version(), "unsupported_objects": other, "message": ""}


def is_confident(det: dict) -> bool:
    return det["confidence"] >= CV_CONF_THRESHOLD


def annotate(img, detections):
    from PIL import ImageDraw
    out = img.copy()
    d = ImageDraw.Draw(out)
    for det in detections:
        x1, y1, x2, y2 = det["box"]
        colour = (34, 139, 34) if is_confident(det) else (230, 140, 0)
        d.rectangle([x1, y1, x2, y2], outline=colour, width=3)
        d.text((x1 + 4, max(0, y1 - 12)), f"{det['class_label']} {det['confidence']:.0%}", fill=colour)
    return out


def vocab_for_class(label: str):
    return db.fetch_one("SELECT * FROM vocabulary_items WHERE object_class=? AND is_published=1", (label,))


def supported_vocab() -> list:
    return db.fetch_all("SELECT * FROM vocabulary_items WHERE object_class!='' AND is_published=1 ORDER BY word")


def build_word_question(vocab: dict, rng=None) -> dict:
    """Cloze question from the example sentence; distractors are the other supported object words."""
    import random
    rng = rng or random.Random()
    blank = re.sub(rf"\b{re.escape(vocab['word'])}\b", "_____", vocab["example_sentence"], count=1, flags=re.I)
    others = [v["word"] for v in supported_vocab() if v["word"] != vocab["word"]]
    opts = rng.sample(others, min(3, len(others))) + [vocab["word"]]
    rng.shuffle(opts)
    return {"text": f"Complete the sentence: {blank}", "options": opts, "answer": vocab["word"]}


def log_recognition(student_id: int, label: str, confidence, version: str) -> int:
    return db.execute("INSERT INTO recognition_logs(student_id,predicted_class,confidence,model_version,timestamp)"
                      " VALUES(?,?,?,?,?)", (student_id, label, confidence, version, now_iso()))


def record_outcome(log_id: int, student_id: int, correct: bool) -> None:
    """Update the recognition log and store an ActivityAttempt (feeds analytics)."""
    with db.session() as c:
        own = c.execute("SELECT 1 FROM recognition_logs WHERE id=? AND student_id=?", (log_id, student_id)).fetchone()
        if not own:
            return
        if correct:
            c.execute("UPDATE recognition_logs SET activity_outcome='correct' WHERE id=?", (log_id,))
        else:
            c.execute("UPDATE recognition_logs SET activity_outcome='incorrect', retry_count=retry_count+1 WHERE id=?", (log_id,))
        act = c.execute("SELECT id FROM learning_activities WHERE topic='Object practice'").fetchone()
        if act:
            now = now_iso()
            c.execute("INSERT INTO activity_attempts(student_id,activity_id,started_at,completed_at,score,max_score,"
                      "content_version) VALUES(?,?,?,?,?,1,'1.0')", (student_id, act["id"], now, now, int(correct)))
