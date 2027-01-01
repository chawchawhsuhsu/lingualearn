"""Flexible AI Study Advisor with Cloudflare Workers AI (default), OpenAI, Gemini, and OpenRouter."""
import json
import os
import re
import urllib.error
import urllib.request

import db
from utils import now_iso


def get_api_config() -> dict:
    """Resolve provider & credentials from DB settings first, then environment variables."""
    saved = db.get_setting("advisor_api_config", {}) or {}
    provider = (
        saved.get("provider")
        or os.getenv("ADVISOR_PROVIDER")
        or "cloudflare"
    ).strip().lower()

    cf_account_id = (
        saved.get("account_id")
        or os.getenv("CLOUDFLARE_ACCOUNT_ID")
        or ""
    ).strip()

    saved_key = (saved.get("api_key") or "").strip()
    if provider == "cloudflare":
        env_key = (os.getenv("CLOUDFLARE_API_TOKEN") or "").strip()
    elif provider == "gemini":
        env_key = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()
    elif provider == "openrouter":
        env_key = (os.getenv("OPENROUTER_API_KEY") or "").strip()
    else:
        env_key = (os.getenv("OPENAI_API_KEY") or "").strip()

    effective_key = saved_key or env_key
    default_models = {
        "cloudflare": "@cf/zai-org/glm-4.7-flash",
        "openai": "gpt-4o-mini",
        "gemini": "gemini-2.5-flash",
        "openrouter": "openai/gpt-4o-mini",
    }
    model = (
        saved.get("model")
        or os.getenv("ADVISOR_MODEL")
        or default_models.get(provider, "@cf/zai-org/glm-4.7-flash")
    ).strip()

    has_key = bool(effective_key and cf_account_id) if provider == "cloudflare" else bool(effective_key)
    return {
        "provider": provider,
        "account_id": cf_account_id,
        "api_key": effective_key,
        "has_key": has_key,
        "model": model,
    }


def save_api_config(provider: str, api_key: str, model: str, account_id: str = "") -> None:
    provider = (provider or "cloudflare").strip().lower()
    current = db.get_setting("advisor_api_config", {}) or {}
    kept_key = api_key.strip() if (api_key or "").strip() else current.get("api_key", "")
    kept_account = account_id.strip() if (account_id or "").strip() else current.get("account_id", "")
    db.set_setting(
        "advisor_api_config",
        {
            "provider": provider,
            "account_id": kept_account,
            "api_key": kept_key,
            "model": (model or "").strip(),
        },
    )


def clear_api_config() -> None:
    db.set_setting("advisor_api_config", {})


def build_user_context(user: dict) -> dict:
    uid = int(user["id"])
    role = user.get("role", "student")
    ctx = {"role": role, "name": user.get("name", "")}

    if role == "student":
        prof = db.fetch_one(
            "SELECT cefr_level, goals FROM student_profiles WHERE user_id=?",
            (uid,),
        )
        recent = db.fetch_all(
            """
            SELECT score, max_score, completed_at
            FROM activity_attempts
            WHERE student_id=?
            ORDER BY id DESC LIMIT 5
            """,
            (uid,),
        )
        avg_pct = None
        if recent:
            ratios = [(r["score"] / r["max_score"]) * 100.0 for r in recent if r["max_score"]]
            if ratios:
                avg_pct = round(sum(ratios) / len(ratios), 1)
        ctx["cefr_level"] = (prof or {}).get("cefr_level", "A1")
        ctx["goals"] = (prof or {}).get("goals", "")
        ctx["recent_avg_pct"] = avg_pct
    return ctx


def _post_json(url: str, payload: dict, headers: dict, timeout: int = 120) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _call_llm(user: dict, question: str, history: list[dict], ctx: dict, cfg: dict) -> tuple[str, str]:
    provider = cfg["provider"]
    api_key = cfg["api_key"]
    model = cfg["model"]

    system_prompt = (
        "You are WEBS AI English Tutor for LinguaLearn, a friendly and experienced English teacher. "
        "Explain English clearly and naturally, adapt to the learner's CEFR level and recent quiz context, "
        "and give clear examples when explaining grammar or vocabulary.\n"
        f"Learner context: {json.dumps(ctx)}"
    )

    turns = [{"role": m["sender_role"], "content": m["message_text"]} for m in history[-8:]]
    turns.append({"role": "user", "content": question})

    if provider == "cloudflare":
        account_id = cfg["account_id"]
        if not account_id:
            raise RuntimeError("Missing Cloudflare Account ID.")
        url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}"
        data = _post_json(
            url,
            {"messages": [{"role": "system", "content": system_prompt}, *turns]},
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=120,
        )
        if not data.get("success", False):
            raise RuntimeError(f"Cloudflare API error: {data.get('errors')}")
        result = data.get("result", {}) or {}
        answer = result.get("response")
        if not answer and result.get("choices"):
            answer = result["choices"][0].get("message", {}).get("content")
        if not answer or not str(answer).strip():
            raise RuntimeError("Unexpected Cloudflare response format.")
        return str(answer).strip(), f"cloudflare:{model}"

    if provider == "gemini":
        contents = []
        for t in turns:
            role = "model" if t["role"] == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": t["content"]}]})
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        data = _post_json(
            url,
            {
                "system_instruction": {"parts": [{"text": system_prompt}]},
                "contents": contents,
            },
            headers={},
            timeout=60,
        )
        text = (
            data.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [{}])[0]
            .get("text", "")
        )
        if not text.strip():
            raise RuntimeError("Empty Gemini response.")
        return text.strip(), f"gemini:{model}"

    if provider == "openrouter":
        url = "https://openrouter.ai/api/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "HTTP-Referer": "https://lingualearn.local",
            "X-Title": "LinguaLearn",
        }
    else:
        url = "https://api.openai.com/v1/chat/completions"
        headers = {"Authorization": f"Bearer {api_key}"}

    data = _post_json(
        url,
        {
            "model": model,
            "messages": [{"role": "system", "content": system_prompt}, *turns],
            "temperature": 0.6,
        },
        headers=headers,
        timeout=60,
    )
    text = data.get("choices", [{}])[0].get("message", {}).get("content", "")
    if not text.strip():
        raise RuntimeError("Empty model response.")
    return text.strip(), f"{provider}:{model}"


def _smart_fallback(question: str, ctx: dict, error_reason: str | None = None) -> tuple[str, str]:
    q = (question or "").strip()
    ql = q.lower()
    level = ctx.get("cefr_level", "A1")
    avg = ctx.get("recent_avg_pct")
    note = (
        f"\n\n*(Offline/fallback mode — {error_reason})*"
        if error_reason
        else "\n\n*(Offline/fallback mode — add your Cloudflare Account ID & API Token above for live answers.)*"
    )

    if re.search(r"\b(hi|hello|hey|good morning|good evening)\b", ql) and len(ql.split()) <= 4:
        return (
            f"Hi {ctx.get('name') or 'there'}! I can explain grammar rules, compare tenses, "
            f"give examples, or review your {level} study goals.{note}",
            "fallback:greeting",
        )

    if "past simple" in ql:
        return (
            "**Past Simple** describes finished actions or states at a specific time in the past.\n"
            "- **Affirmative:** `subject + verb-ed` (or irregular past) — *I visited Yangon yesterday.*\n"
            "- **Negative:** `did not (didn't) + base verb` — *She didn't finish the quiz.*\n"
            "- **Question:** `Did + subject + base verb?` — *Did you review the notes?*\n"
            "- **Clue words:** *yesterday, last week, in 2024, two days ago.*"
            + note,
            "fallback:grammar",
        )

    if "narrative tense" in ql:
        return (
            "**Narrative tenses** are the past forms used together to tell stories:\n"
            "- **Past simple:** main sequence of events (*We arrived and ordered tea.*)\n"
            "- **Past continuous:** background action in progress (*It was raining when we left.*)\n"
            "- **Past perfect:** an earlier event before another past moment (*They had already started.*)\n"
            "- **Past perfect continuous:** duration leading up to a past point (*I had been waiting for an hour.*)"
            + note,
            "fallback:grammar",
        )

    avg_line = f" (Your recent quiz average is {avg}%.)" if avg is not None else ""
    return (
        f"For **\"{q}\"** ({level} level{avg_line}): check the core meaning, form "
        "(affirmative/negative/question), and one real example sentence."
        + note,
        "fallback:general",
    )


def ask_advisor(user: dict, question: str) -> tuple[str, str]:
    uid = int(user["id"])
    clean_q = (question or "").strip()
    if not clean_q:
        return "Please type a question first.", "none"

    ctx = build_user_context(user)
    ctx_json = json.dumps(ctx)
    history = get_history(uid, limit=12)
    cfg = get_api_config()

    if cfg["has_key"]:
        try:
            reply, source = _call_llm(user, clean_q, history, ctx, cfg)
        except urllib.error.HTTPError as exc:
            reply, source = _smart_fallback(clean_q, ctx, f"HTTP {exc.code} from {cfg['provider']}")
        except Exception as exc:
            reply, source = _smart_fallback(clean_q, ctx, f"{cfg['provider']} error: {exc}")
    else:
        reply, source = _smart_fallback(clean_q, ctx)

    ts = now_iso()
    meta_json = json.dumps({**ctx, "source": source})
    with db.session() as c:
        c.execute(
            """
            INSERT INTO advisor_messages(user_id, sender_role, message_text, context_json, created_at)
            VALUES(?, 'user', ?, ?, ?)
            """,
            (uid, clean_q, ctx_json, ts),
        )
        c.execute(
            """
            INSERT INTO advisor_messages(user_id, sender_role, message_text, context_json, created_at)
            VALUES(?, 'assistant', ?, ?, ?)
            """,
            (uid, reply, meta_json, ts),
        )
    return reply, source


def get_history(user_id: int, limit: int = 40):
    return db.fetch_all(
        """
        SELECT id, sender_role, message_text, context_json, created_at
        FROM advisor_messages
        WHERE user_id=?
        ORDER BY id ASC
        LIMIT ?
        """,
        (user_id, limit),
    )


def clear_history(user_id: int) -> None:
    db.execute("DELETE FROM advisor_messages WHERE user_id=?", (user_id,))
