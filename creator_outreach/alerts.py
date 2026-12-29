"""Dashboard + alerts: everything that needs attention today."""
from datetime import date, timedelta

from .models import PIPELINE_STATUSES
from .outreach import follow_ups_due
from .performance import campaign_budget

OPEN_STATUSES = ("agreed", "content-due", "submitted", "approved")


def _parse(value):
    return date.fromisoformat(value) if value else None


def build_dashboard(data, today=None):
    today = today or date.today()
    creators, campaigns, assignments = (data["creators"], data["campaigns"],
                                        data["assignments"])
    by_creator = {c["id"]: c for c in creators}
    by_campaign = {c["id"]: c for c in campaigns}

    pipeline = {status: 0 for status in PIPELINE_STATUSES}
    for creator in creators:
        pipeline[creator["status"]] = pipeline.get(creator["status"], 0) + 1

    overdue, due_soon, missing_disclosure = [], [], []
    usage_expiring, unpaid_live = [], []
    for a in assignments:
        if a["status"] == "cancelled":
            continue
        due = _parse(a["due_date"])
        if a["status"] in OPEN_STATUSES and due:
            if due < today:
                overdue.append(a)
            elif due <= today + timedelta(days=3):
                due_soon.append(a)
        if a["status"] in ("live", "paid") and a["disclosure_required"] \
                and not a["disclosure_confirmed"]:
            missing_disclosure.append(a)
        expiry = _parse(a["usage_rights_expiry"])
        if expiry and today <= expiry <= today + timedelta(days=14):
            usage_expiring.append(a)
        if a["status"] == "live":
            unpaid_live.append(a)

    over_budget = [c for c in campaigns
                   if campaign_budget(c, assignments)["over_budget"]]
    assigned_creator_ids = {a["creator_id"] for a in assignments
                            if a["status"] != "cancelled"}
    booked_without_assignment = [c for c in creators
                                 if c["status"] == "booked"
                                 and c["id"] not in assigned_creator_ids]

    return {
        "today": today.isoformat(),
        "pipeline": pipeline,
        "follow_ups_due": follow_ups_due(creators, today),
        "overdue": overdue,
        "due_soon": due_soon,
        "missing_disclosure": missing_disclosure,
        "usage_expiring": usage_expiring,
        "unpaid_live": unpaid_live,
        "over_budget_campaigns": over_budget,
        "booked_without_assignment": booked_without_assignment,
        "creators_by_id": by_creator,
        "campaigns_by_id": by_campaign,
        "counts": {"creators": len(creators), "campaigns": len(campaigns),
                   "assignments": len(assignments)},
    }


def alert_count(dashboard):
    return sum(len(dashboard[key]) for key in
               ("follow_ups_due", "overdue", "due_soon", "missing_disclosure",
                "usage_expiring", "unpaid_live", "over_budget_campaigns",
                "booked_without_assignment"))
