"""Time and formatting helpers. All timestamps are stored as UTC ISO strings."""
from datetime import datetime, timedelta, timezone

from config import TZ_OFFSET_HOURS

UTC = timezone.utc
ISO = "%Y-%m-%dT%H:%M:%S"


def now_utc() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


def now_iso() -> str:
    return now_utc().strftime(ISO)


def to_iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime(ISO)


def parse_iso(s: str) -> datetime:
    return datetime.strptime(s, ISO).replace(tzinfo=UTC)


def to_local(dt: datetime) -> datetime:
    return dt.astimezone(UTC) + timedelta(hours=TZ_OFFSET_HOURS)


def local_to_utc(naive_local: datetime) -> datetime:
    return (naive_local - timedelta(hours=TZ_OFFSET_HOURS)).replace(tzinfo=UTC)


def tz_label() -> str:
    return "UTC" if TZ_OFFSET_HOURS == 0 else f"UTC{TZ_OFFSET_HOURS:+d}"


def fmt_local(iso: str) -> str:
    return to_local(parse_iso(iso)).strftime("%a %d %b %H:%M")


def fmt_date(iso: str) -> str:
    return to_local(parse_iso(iso)).strftime("%d %b %Y")


def slot_periods(start_iso: str) -> set:
    """Time-of-day period(s) of a slot (local time). Weekend is added on Sat/Sun."""
    d = to_local(parse_iso(start_iso))
    p = "Morning" if d.hour < 12 else ("Afternoon" if d.hour < 17 else "Evening")
    out = {p}
    if d.weekday() >= 5:
        out.add("Weekend")
    return out


def pct(score, maximum) -> float:
    return (score / maximum) if maximum else 0.0


def split_csv(s: str) -> list:
    return [x.strip() for x in (s or "").split(",") if x.strip()]
