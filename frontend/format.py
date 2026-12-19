"""Date/time and label formatting for the UI and PDF."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple, Union
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import config


def _tz(name: Optional[str] = None):
    try:
        return ZoneInfo(name or config.TIMEZONE)
    except Exception:
        return timezone.utc


def to_local(value: Union[str, datetime], tz: Optional[str] = None) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00")) if isinstance(value, str) else value
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(_tz(tz))


def fmt_time(dt: datetime) -> str:
    return f"{dt.hour % 12 or 12}:{dt:%M} {'AM' if dt.hour < 12 else 'PM'}"


def fmt_dt(value: Union[str, datetime], tz: Optional[str] = None) -> str:
    """'18 Dec 2026, 6:15 PM'"""
    dt = to_local(value, tz)
    return f"{dt.day} {dt:%b %Y}, {fmt_time(dt)}"


def short_url(url: str, width: int = 26) -> str:
    p = urlparse(url)
    text = (p.netloc.removeprefix("www.") + (p.path if p.path != "/" else "")).rstrip("/") or url
    return text if len(text) <= width else text[: width - 1] + "…"


def score_badge(score: Optional[float]) -> str:
    return "⚪" if score is None else "🟢" if score >= 90 else "🟡" if score >= 75 else "🔴"


def group_scans(rows: List[Dict], tz: Optional[str] = None, now: Optional[datetime] = None) -> List[Tuple[str, List[Dict]]]:
    """Groups history rows like a chat list: Today / Yesterday / Previous 7 days / Older."""
    now_local = to_local(now or datetime.now(timezone.utc), tz)
    today = now_local.date()
    order = ["Today", "Yesterday", "Previous 7 days", "Older"]
    groups: Dict[str, List[Dict]] = {k: [] for k in order}
    for r in rows:
        d = to_local(r["created_at"], tz).date()
        age = (today - d).days
        key = "Today" if age <= 0 else "Yesterday" if age == 1 else "Previous 7 days" if age <= 7 else "Older"
        groups[key].append(r)
    return [(k, groups[k]) for k in order if groups[k]]
