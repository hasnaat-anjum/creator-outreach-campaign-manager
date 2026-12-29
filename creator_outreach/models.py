"""Data model + validation for creators, campaigns and assignments.

Records are plain dicts (JSON-friendly). Validation raises ValueError with
a field-level message so the CLI and CSV importer can show exactly what
is wrong with a row instead of failing silently.
"""
import re
from datetime import date

PLATFORMS = ("instagram", "tiktok", "youtube", "x", "linkedin", "facebook")
PIPELINE_STATUSES = ("prospect", "contacted", "replied", "negotiating",
                     "booked", "declined", "ghosted")
CAMPAIGN_STATUSES = ("planned", "active", "paused", "completed", "cancelled")
DELIVERABLE_TYPES = ("reel", "post", "story", "video", "ugc", "live")
ASSIGNMENT_STATUSES = ("agreed", "content-due", "submitted", "approved",
                       "live", "paid", "cancelled")
METRIC_FIELDS = ("views", "likes", "comments", "shares", "saves",
                 "clicks", "orders", "revenue_cents")

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def parse_date(value, field="date"):
    """Validate an ISO date string (''/None -> ''). Returns '' or ISO str."""
    if value in (None, ""):
        return ""
    try:
        return date.fromisoformat(str(value).strip()).isoformat()
    except ValueError:
        raise ValueError(f"{field} must be a date like 2026-12-29, got {value!r}")


def _non_negative_int(value, field):
    if isinstance(value, bool):
        raise ValueError(f"{field} must be a whole number, got {value!r}")
    try:
        number = int(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        raise ValueError(f"{field} must be a whole number, got {value!r}")
    if number < 0:
        raise ValueError(f"{field} must not be negative, got {value!r}")
    return number


def _choice(value, allowed, field):
    value = str(value or "").strip().lower()
    if value not in allowed:
        raise ValueError(f"{field} must be one of {', '.join(allowed)}, got {value!r}")
    return value


def normalize_handle(handle):
    return str(handle or "").strip().lstrip("@").strip()


def validate_creator(raw):
    """Return a clean creator dict (without id) or raise ValueError."""
    name = str(raw.get("name") or "").strip()
    if not name:
        raise ValueError("name is required")
    handle = normalize_handle(raw.get("handle"))
    if not handle:
        raise ValueError("handle is required")
    email = str(raw.get("email") or "").strip()
    if email and not _EMAIL_RE.match(email):
        raise ValueError(f"email looks invalid: {email!r}")
    try:
        engagement = float(str(raw.get("engagement_rate", 0) or 0).rstrip("%"))
    except ValueError:
        raise ValueError(f"engagement_rate must be a number (percent), got {raw.get('engagement_rate')!r}")
    if not 0 <= engagement <= 100:
        raise ValueError(f"engagement_rate must be between 0 and 100, got {engagement}")
    tags = raw.get("tags") or []
    if isinstance(tags, str):
        tags = [t.strip() for t in re.split(r"[;,]", tags) if t.strip()]
    return {
        "name": name,
        "handle": handle,
        "platform": _choice(raw.get("platform"), PLATFORMS, "platform"),
        "niche": str(raw.get("niche") or "").strip(),
        "followers": _non_negative_int(raw.get("followers", 0), "followers"),
        "avg_views": _non_negative_int(raw.get("avg_views", 0), "avg_views"),
        "engagement_rate": round(engagement, 4),
        "email": email,
        "rate_cents": _non_negative_int(raw.get("rate_cents", 0), "rate_cents"),
        "location": str(raw.get("location") or "").strip(),
        "tags": [str(t).strip() for t in tags if str(t).strip()],
        "status": _choice(raw.get("status") or "prospect", PIPELINE_STATUSES, "status"),
        "last_contacted": parse_date(raw.get("last_contacted"), "last_contacted"),
        "outreach_count": _non_negative_int(raw.get("outreach_count", 0), "outreach_count"),
        "notes": str(raw.get("notes") or "").strip(),
    }


def validate_campaign(raw):
    name = str(raw.get("name") or "").strip()
    if not name:
        raise ValueError("name is required")
    start = parse_date(raw.get("start_date"), "start_date")
    end = parse_date(raw.get("end_date"), "end_date")
    if start and end and end < start:
        raise ValueError(f"end_date {end} is before start_date {start}")
    return {
        "name": name,
        "brand": str(raw.get("brand") or "").strip(),
        "budget_cents": _non_negative_int(raw.get("budget_cents", 0), "budget_cents"),
        "start_date": start,
        "end_date": end,
        "goal": str(raw.get("goal") or "").strip(),
        "status": _choice(raw.get("status") or "planned", CAMPAIGN_STATUSES, "status"),
    }


def empty_metrics():
    return {field: 0 for field in METRIC_FIELDS}


def validate_assignment(raw):
    creator_id = _non_negative_int(raw.get("creator_id", 0), "creator_id")
    campaign_id = _non_negative_int(raw.get("campaign_id", 0), "campaign_id")
    if not creator_id:
        raise ValueError("creator_id is required")
    if not campaign_id:
        raise ValueError("campaign_id is required")
    metrics = empty_metrics()
    for field, value in (raw.get("metrics") or {}).items():
        if field not in METRIC_FIELDS:
            raise ValueError(f"unknown metric {field!r}; expected one of {', '.join(METRIC_FIELDS)}")
        metrics[field] = _non_negative_int(value, f"metrics.{field}")
    return {
        "creator_id": creator_id,
        "campaign_id": campaign_id,
        "deliverable": _choice(raw.get("deliverable") or "post", DELIVERABLE_TYPES, "deliverable"),
        "due_date": parse_date(raw.get("due_date"), "due_date"),
        "fee_cents": _non_negative_int(raw.get("fee_cents", 0), "fee_cents"),
        "product_value_cents": _non_negative_int(raw.get("product_value_cents", 0), "product_value_cents"),
        "usage_rights_expiry": parse_date(raw.get("usage_rights_expiry"), "usage_rights_expiry"),
        "disclosure_required": bool(raw.get("disclosure_required", True)),
        "disclosure_confirmed": bool(raw.get("disclosure_confirmed", False)),
        "status": _choice(raw.get("status") or "agreed", ASSIGNMENT_STATUSES, "status"),
        "post_url": str(raw.get("post_url") or "").strip(),
        "metrics": metrics,
    }
