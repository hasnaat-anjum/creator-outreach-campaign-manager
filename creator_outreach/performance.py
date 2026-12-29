"""Performance maths: CPM, CPE, CPC, cost per order, ROAS/ROI.

Cost of an assignment = fee + product value (both integer cents).
Any metric whose denominator is zero returns None (shown as 'n/a')
instead of crashing or inventing a number.
"""


def assignment_cost(assignment):
    return assignment.get("fee_cents", 0) + assignment.get("product_value_cents", 0)


def engagements(metrics):
    return (metrics.get("likes", 0) + metrics.get("comments", 0)
            + metrics.get("shares", 0) + metrics.get("saves", 0))


def _div(numerator, denominator):
    return numerator / denominator if denominator else None


def metrics_summary(cost_cents, metrics):
    """All headline metrics for one cost + one metrics dict."""
    eng = engagements(metrics)
    views = metrics.get("views", 0)
    revenue = metrics.get("revenue_cents", 0)
    return {
        "cost_cents": cost_cents,
        "views": views,
        "engagements": eng,
        "clicks": metrics.get("clicks", 0),
        "orders": metrics.get("orders", 0),
        "revenue_cents": revenue,
        "cpm_cents": _div(cost_cents * 1000, views),
        "cpe_cents": _div(cost_cents, eng),
        "cpc_cents": _div(cost_cents, metrics.get("clicks", 0)),
        "cost_per_order_cents": _div(cost_cents, metrics.get("orders", 0)),
        "roas": _div(revenue, cost_cents),
        "roi_percent": (_div(revenue - cost_cents, cost_cents) * 100
                        if cost_cents else None),
        "engagement_rate_percent": (_div(eng, views) * 100 if views else None),
    }


def assignment_performance(assignment):
    return metrics_summary(assignment_cost(assignment), assignment["metrics"])


def _aggregate(assignments):
    """Sum cost + metrics across assignments, then summarise once.
    Only measured work counts (live/paid, or metrics recorded): charging
    a not-yet-posted deliverable against ROAS would punish creators for
    posts that have not run. Cancelled assignments never count."""
    live = [a for a in assignments if a["status"] != "cancelled"
            and (a["status"] in ("live", "paid") or a["metrics"].get("views"))]
    cost = sum(assignment_cost(a) for a in live)
    totals = {}
    for a in live:
        for field, value in a["metrics"].items():
            totals[field] = totals.get(field, 0) + value
    return cost, totals, live


def campaign_budget(campaign, assignments):
    """Committed = every non-cancelled assignment; spent = paid ones;
    remaining = budget - committed (negative means over budget)."""
    mine = [a for a in assignments if a["campaign_id"] == campaign["id"]]
    committed = sum(assignment_cost(a) for a in mine if a["status"] != "cancelled")
    spent = sum(assignment_cost(a) for a in mine if a["status"] == "paid")
    return {"budget_cents": campaign["budget_cents"],
            "committed_cents": committed,
            "spent_cents": spent,
            "remaining_cents": campaign["budget_cents"] - committed,
            "over_budget": committed > campaign["budget_cents"]}


def campaign_performance(campaign, assignments):
    mine = [a for a in assignments if a["campaign_id"] == campaign["id"]]
    cost, totals, live = _aggregate(mine)
    summary = metrics_summary(cost, totals)
    summary.update(campaign_budget(campaign, assignments))
    summary["assignments"] = sum(1 for a in mine if a["status"] != "cancelled")
    summary["live_posts"] = sum(1 for a in live if a["status"] in ("live", "paid"))
    return summary


def creator_performance(creator, assignments):
    mine = [a for a in assignments if a["creator_id"] == creator["id"]]
    cost, totals, live = _aggregate(mine)
    summary = metrics_summary(cost, totals)
    summary["assignments"] = sum(1 for a in mine if a["status"] != "cancelled")
    return summary


def creator_rankings(creators, assignments):
    """Creators with at least one measured assignment, best ROAS first
    (ties / no revenue fall back to cheapest CPE)."""
    rows = []
    for creator in creators:
        perf = creator_performance(creator, assignments)
        if perf["assignments"] and (perf["views"] or perf["engagements"]):
            rows.append((creator, perf))
    rows.sort(key=lambda row: (-(row[1]["roas"] or 0),
                               row[1]["cpe_cents"] if row[1]["cpe_cents"] is not None else 1e18))
    return rows
