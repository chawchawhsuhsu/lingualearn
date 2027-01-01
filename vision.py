"""Computer-vision module: validated image decode -> YOLO / open-vocab inference -> vocab enrichment.

Privacy: images are resized in memory (max 1024x1024 RGB). When local YOLO runs, nothing
leaves the machine; if the optional cloud vision fallback is enabled, the image is sent
to the configured provider. If Ultralytics is unavailable, the rest of the app keeps working
and students can use the manual word picker (blueprint section 9.5).
"""
import base64
import io
import json
import os
import re
import time
import urllib.error
import urllib.request
from functools import lru_cache

import db
from config import (
    CV_CONF_THRESHOLD,
    CV_MIN_CONF,
    CV_MODEL_NAME,
    MAX_IMAGE_PIXELS,
    MAX_UPLOAD_MB,
)
from utils import now_iso

# Kept for coverage checks and DB enrichment, not as a hard rejection filter.
SUPPORTED_CLASSES = ["book", "bottle", "chair", "cell phone", "laptop", "cup", "backpack", "clock"]
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


def _get_secret(key: str, default: str = "") -> str:
    """Read from env first, then Streamlit secrets safely if available."""
    val = os.getenv(key)
    if val:
        return str(val).strip()
    try:
        import streamlit as st
        if key in st.secrets:
            return str(st.secrets[key]).strip()
    except Exception:
        pass
    return default


def _normalize_label(label: str) -> str:
    return " ".join((label or "").strip().lower().split())


def _dedupe_detections(detections: list[dict]) -> list[dict]:
    """Merge duplicate labels by keeping the highest-confidence entry."""
    best_by_label: dict[str, dict] = {}
    for det in detections:
        label = _normalize_label(det.get("class_label", ""))
        if not label:
            continue
        conf = round(max(0.0, min(1.0, float(det.get("confidence", 0.0)))), 3)
        entry = {
            "class_label": label,
            "confidence": conf,
            "in_vocab": bool(det.get("in_vocab", vocab_for_class(label) is not None)),
        }
        if "box" in det and det["box"] is not None:
            entry["box"] = [round(float(x), 1) for x in det["box"]]
        if label not in best_by_label or entry["confidence"] > best_by_label[label]["confidence"]:
            best_by_label[label] = entry
    out = list(best_by_label.values())
    out.sort(key=lambda d: (-int(d["in_vocab"]), -d["confidence"], d["class_label"]))
    return out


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
    return {
        "supported": [c for c in SUPPORTED_CLASSES if c in names],
        "missing": [c for c in SUPPORTED_CLASSES if c not in names],
    }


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


def _image_to_jpeg_bytes(img, quality: int = 85) -> bytes:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


def _extract_json_object(text: str) -> dict | None:
    if not text:
        return None
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.S)
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        brace_match = re.search(r"\{.*\}", cleaned, flags=re.S)
        if brace_match:
            cleaned = brace_match.group(0)
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def detect_open_vocab(img, timeout_s: int = 20) -> dict:
    """Open-vocabulary fallback via Cloudflare Workers AI vision model (if configured)."""
    account_id = _get_secret("CLOUDFLARE_ACCOUNT_ID")
    api_token = _get_secret("CLOUDFLARE_API_TOKEN")
    model_name = _get_secret("VISION_FALLBACK_MODEL", "@cf/llava-hf/llava-1.5-7b-hf")

    if not account_id or not api_token:
        return {
            "status": "unconfigured",
            "detections": [],
            "inference_ms": 0,
            "model_version": "manual-selection",
            "message": "Open-vocabulary vision fallback is not configured.",
        }

    jpeg_b64 = base64.b64encode(_image_to_jpeg_bytes(img)).decode("ascii")
    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model_name}"
    payload = {
        "prompt": (
            "Identify the main everyday physical object in this image for an English learner. "
            "Reply ONLY with compact JSON: "
            '{"label":"singular noun (e.g. fan, book, cup)","confidence":0.0-1.0,"definition":"short plain meaning","example":"short sentence using the word"}'
        ),
        "image": f"data:image/jpeg;base64,{jpeg_b64}",
        "max_tokens": 180,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return {
            "status": "error",
            "detections": [],
            "inference_ms": int((time.perf_counter() - t0) * 1000),
            "model_version": model_name,
            "message": f"Open-vocab vision request failed: {e}",
        }

    ms = int((time.perf_counter() - t0) * 1000)
    try:
        envelope = json.loads(raw)
        result = envelope.get("result", envelope)
        text = result.get("response") if isinstance(result, dict) else str(result)
    except Exception:
        text = raw

    parsed = _extract_json_object(text or "")
    label = _normalize_label((parsed or {}).get("label", ""))
    if not label:
        fallback_words = re.findall(r"[a-z][a-z -]{1,30}", (text or "").lower())
        label = _normalize_label(fallback_words[0]) if fallback_words else ""

    if not label:
        return {
            "status": "none_detected",
            "detections": [],
            "inference_ms": ms,
            "model_version": model_name,
            "message": "Could not identify an object from the image.",
        }

    conf = (parsed or {}).get("confidence", 0.75)
    det = _dedupe_detections([{
        "class_label": label,
        "confidence": conf,
        "in_vocab": vocab_for_class(label) is not None,
    }])
    if parsed:
        if parsed.get("definition"):
            det[0]["definition"] = str(parsed["definition"]).strip()
        if parsed.get("example"):
            det[0]["example_sentence"] = str(parsed["example"]).strip()

    return {
        "status": "ok",
        "detections": det,
        "inference_ms": ms,
        "model_version": model_name,
        "unsupported_objects": 0,
        "message": "",
    }


def detect(img, conf_min: float = CV_MIN_CONF, open_vocab: bool = True) -> dict:
    """Run YOLO detection first, keeping non-COCO labels and falling back to open-vocab if needed."""
    model, msg = load_detector()
    yolo_dets, other = [], 0
    yolo_ms = 0

    if model is not None:
        t0 = time.perf_counter()
        try:
            res = model(img, conf=conf_min, iou=0.5, agnostic_nms=True, verbose=False)[0]
            yolo_ms = int((time.perf_counter() - t0) * 1000)
            for b in res.boxes:
                label = _normalize_label(model.names[int(b.cls[0])])
                conf = round(float(b.conf[0]), 3)
                box = [round(float(x), 1) for x in b.xyxy[0].tolist()]
                in_vocab = label in SUPPORTED_CLASSES or (vocab_for_class(label) is not None)
                if not in_vocab:
                    other += 1
                yolo_dets.append({
                    "class_label": label,
                    "confidence": conf,
                    "box": box,
                    "in_vocab": in_vocab,
                })
        except Exception as e:
            yolo_dets = []
            msg = f"Detection failed: {e}"

    yolo_dets = _dedupe_detections(yolo_dets)
    confident_yolo = [d for d in yolo_dets if is_confident(d)]

    if confident_yolo:
        return {
            "status": "ok",
            "detections": yolo_dets,
            "inference_ms": yolo_ms,
            "model_version": model_version(),
            "unsupported_objects": other,
            "message": "",
        }

    if open_vocab:
        fallback = detect_open_vocab(img)
        if fallback.get("status") == "ok" and fallback.get("detections"):
            fallback["yolo_fallback_count"] = len(yolo_dets)
            return fallback

    if yolo_dets:
        return {
            "status": "low_confidence",
            "detections": yolo_dets,
            "inference_ms": yolo_ms,
            "model_version": model_version(),
            "unsupported_objects": other,
            "message": "Low confidence match—review carefully or choose a word manually.",
        }

    if model is None:
        return {
            "status": "model_unavailable",
            "detections": [],
            "message": msg,
            "inference_ms": 0,
            "model_version": "manual-selection",
        }

    return {
        "status": "none_supported",
        "detections": [],
        "inference_ms": yolo_ms,
        "model_version": model_version(),
        "unsupported_objects": other,
        "message": msg,
    }


def is_confident(det: dict) -> bool:
    return float(det.get("confidence", 0.0)) >= CV_CONF_THRESHOLD


def annotate(img, detections):
    from PIL import ImageDraw

    out = img.copy()
    d = ImageDraw.Draw(out)
    for det in detections:
        if "box" not in det or len(det["box"]) != 4:
            continue
        x1, y1, x2, y2 = det["box"]
        colour = (34, 139, 34) if is_confident(det) else (230, 140, 0)
        d.rectangle([x1, y1, x2, y2], outline=colour, width=3)
        d.text((x1 + 4, max(0, y1 - 12)), f"{det['class_label']} {det['confidence']:.0%}", fill=colour)
    return out


def vocab_for_class(label: str):
    clean = _normalize_label(label)
    if not clean:
        return None
    return db.fetch_one(
        "SELECT * FROM vocabulary_items WHERE LOWER(object_class)=? AND is_published=1",
        (clean,),
    )


def supported_vocab() -> list:
    return db.fetch_all(
        "SELECT * FROM vocabulary_items WHERE object_class!='' AND is_published=1 ORDER BY word"
    )


def build_word_question(vocab: dict, rng=None) -> dict:
    """Cloze question from the example sentence; distractors are deduplicated vocabulary words."""
    import random

    rng = rng or random.Random()
    word = str(vocab.get("word", "")).strip()
    example = str(vocab.get("example_sentence", "")).strip()
    blank = re.sub(rf"\b{re.escape(word)}\b", "_____", example, count=1, flags=re.I) if word else example
    others = list(dict.fromkeys(
        v["word"] for v in supported_vocab()
        if v.get("word") and v["word"].lower() != word.lower()
    ))
    distractors = rng.sample(others, min(3, len(others)))
    opts = list(dict.fromkeys(distractors + ([word] if word else [])))
    rng.shuffle(opts)
    return {"text": f"Complete the sentence: {blank}", "options": opts, "answer": word}


def log_recognition(student_id: int, label: str, confidence, version: str) -> int:
    return db.execute(
        "INSERT INTO recognition_logs(student_id,predicted_class,confidence,model_version,timestamp)"
        " VALUES(?,?,?,?,?)",
        (student_id, _normalize_label(label), confidence, version, now_iso()),
    )


def record_outcome(log_id: int, student_id: int, correct: bool) -> None:
    """Update the recognition log and store an ActivityAttempt (feeds analytics)."""
    with db.session() as c:
        own = c.execute(
            "SELECT 1 FROM recognition_logs WHERE id=? AND student_id=?",
            (log_id, student_id),
        ).fetchone()
        if not own:
            return
        if correct:
            c.execute("UPDATE recognition_logs SET activity_outcome='correct' WHERE id=?", (log_id,))
        else:
            c.execute(
                "UPDATE recognition_logs SET activity_outcome='incorrect', retry_count=retry_count+1 WHERE id=?",
                (log_id,),
            )
        act = c.execute(
            "SELECT id FROM learning_activities WHERE topic='Object practice'"
        ).fetchone()
        if act:
            now = now_iso()
            c.execute(
                "INSERT INTO activity_attempts(student_id,activity_id,started_at,completed_at,score,max_score,"
                "content_version) VALUES(?,?,?,?,?,1,'1.0')",
                (student_id, act["id"], now, now, int(correct)),
            )
