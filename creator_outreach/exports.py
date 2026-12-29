"""CSV import/export and campaign reports (Markdown / JSON / CSV / HTML).

CSV import tolerates the header names people actually have in spreadsheets
(aliases below), deduplicates on handle+platform, and reports bad rows
instead of aborting the whole import.
"""
import csv
import html
import io
import json

from .models import validate_creator
from .money import format_money, format_percent, format_ratio, parse_money
from .performance import (assignment_cost, assignment_performance,
                          campaign_performance, creator_rankings)
from .vetting import vet_creator

HEADER_ALIASES = {
    "name": "name", "creator": "name", "creator name": "name", "full name": "name",
    "handle": "handle", "username": "handle", "@handle": "handle", "account": "handle",
    "platform": "platform", "channel": "platform", "network": "platform",
    "niche": "niche", "category": "niche", "topic": "niche",
    "followers": "followers", "follower count": "followers",
    "subs": "followers", "subscribers": "followers", "audience": "followers",
    "avg_views": "avg_views", "avg views": "avg_views",
    "average views": "avg_views", "views": "avg_views",
    "engagement_rate": "engagement_rate", "engagement rate": "engagement_rate",
    "engagement": "engagement_rate", "er": "engagement_rate", "er %": "engagement_rate",
    "email": "email", "contact email": "email", "contact": "email",
    "rate": "rate", "rate_per_post": "rate", "rate per post": "rate",
    "price": "rate", "fee": "rate", "cost": "rate",
    "location": "location", "country": "location", "city": "location",
    "tags": "tags", "status": "status", "pipeline status": "status",
    "pipeline": "status", "notes": "notes", "note": "notes",
    "last_contacted": "last_contacted", "last contacted": "last_contacted",
}

CREATOR_CSV_FIELDS = ("id", "name", "handle", "platform", "niche", "followers",
                      "avg_views", "engagement_rate", "email", "rate",
                      "location", "tags", "status", "last_contacted", "notes")


def import_creators_csv(store, text):
    """Import creators from CSV text. Returns (added, duplicates, errors)
    where errors is a list of 'row N: message' strings."""
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("CSV file is empty or has no header row")
    field_map = {}
    for header in reader.fieldnames:
        canonical = HEADER_ALIASES.get((header or "").strip().lower())
        if canonical:
            field_map[header] = canonical
    if "handle" not in field_map.values() or "platform" not in field_map.values():
        raise ValueError("CSV needs at least a handle/username column and a "
                         "platform column")
    existing = {(c["handle"].lower(), c["platform"]) for c in store.data["creators"]}
    added, duplicates, errors = [], 0, []
    for row_number, row in enumerate(reader, start=2):
        raw = {}
        for header, canonical in field_map.items():
            value = (row.get(header) or "").strip()
            if value:
                raw[canonical] = value
        try:
            if "rate" in raw:
                raw["rate_cents"] = parse_money(raw.pop("rate"))
            creator = validate_creator(raw)
        except ValueError as exc:
            errors.append(f"row {row_number}: {exc}")
            continue
        key = (creator["handle"].lower(), creator["platform"])
        if key in existing:
            duplicates += 1
            continue
        existing.add(key)
        added.append(store.add("creator", creator))
    return added, duplicates, errors


def export_creators_csv(creators):
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=CREATOR_CSV_FIELDS)
    writer.writeheader()
    for c in creators:
        writer.writerow({
            "id": c["id"], "name": c["name"], "handle": c["handle"],
            "platform": c["platform"], "niche": c["niche"],
            "followers": c["followers"], "avg_views": c["avg_views"],
            "engagement_rate": c["engagement_rate"], "email": c["email"],
            "rate": f"{c['rate_cents'] / 100:.2f}", "location": c["location"],
            "tags": ";".join(c["tags"]), "status": c["status"],
            "last_contacted": c["last_contacted"], "notes": c["notes"],
        })
    return out.getvalue()


def campaign_report_data(store, campaign):
    assignments = [a for a in store.data["assignments"]
                   if a["campaign_id"] == campaign["id"]]
    creators = {c["id"]: c for c in store.data["creators"]}
    rows = []
    for a in sorted(assignments, key=lambda x: x["id"]):
        creator = creators.get(a["creator_id"], {})
        perf = assignment_performance(a)
        rows.append({
            "assignment_id": a["id"], "creator": creator.get("name", "?"),
            "handle": creator.get("handle", ""), "platform": creator.get("platform", ""),
            "deliverable": a["deliverable"], "status": a["status"],
            "due_date": a["due_date"], "cost_cents": assignment_cost(a),
            "post_url": a["post_url"], **perf,
        })
    return {"campaign": campaign,
            "summary": campaign_performance(campaign, store.data["assignments"]),
            "assignments": rows,
            "rankings": [{"creator": c["name"], "handle": c["handle"],
                          "roas": p["roas"], "cpe_cents": p["cpe_cents"]}
                         for c, p in creator_rankings(store.data["creators"],
                                                      store.data["assignments"])]}


def _summary_lines(summary):
    return [
        ("Budget", format_money(summary["budget_cents"])),
        ("Committed", format_money(summary["committed_cents"])),
        ("Spent (paid)", format_money(summary["spent_cents"])),
        ("Remaining", format_money(summary["remaining_cents"])),
        ("Assignments", str(summary["assignments"])),
        ("Live posts", str(summary["live_posts"])),
        ("Total views", f"{summary['views']:,}"),
        ("Engagements", f"{summary['engagements']:,}"),
        ("Clicks", f"{summary['clicks']:,}"),
        ("Orders", f"{summary['orders']:,}"),
        ("Revenue", format_money(summary["revenue_cents"])),
        ("CPM", format_money(summary["cpm_cents"])),
        ("CPE", format_money(summary["cpe_cents"])),
        ("CPC", format_money(summary["cpc_cents"])),
        ("Cost per order", format_money(summary["cost_per_order_cents"])),
        ("ROAS", format_ratio(summary["roas"])),
        ("ROI", format_percent(summary["roi_percent"])),
        ("Engagement rate", format_percent(summary["engagement_rate_percent"])),
    ]


def campaign_report_markdown(store, campaign):
    report = campaign_report_data(store, campaign)
    lines = [f"# Campaign report: {campaign['name']}", "",
             f"Brand: {campaign['brand'] or '—'} · Status: {campaign['status']} · "
             f"{campaign['start_date'] or '?'} to {campaign['end_date'] or '?'}",
             f"Goal: {campaign['goal'] or '—'}", "", "## Summary", ""]
    lines += [f"- **{label}:** {value}" for label, value in _summary_lines(report["summary"])]
    lines += ["", "## Assignments", "",
              "| Creator | Platform | Deliverable | Status | Cost | Views | CPM | CPE | ROAS |",
              "|---|---|---|---|---:|---:|---:|---:|---:|"]
    for r in report["assignments"]:
        lines.append(f"| {r['creator']} (@{r['handle']}) | {r['platform']} | "
                     f"{r['deliverable']} | {r['status']} | {format_money(r['cost_cents'])} | "
                     f"{r['views']:,} | {format_money(r['cpm_cents'])} | "
                     f"{format_money(r['cpe_cents'])} | {format_ratio(r['roas'])} |")
    if report["rankings"]:
        lines += ["", "## Creator ranking (all campaigns, by ROAS)", ""]
        lines += [f"{i}. {r['creator']} (@{r['handle']}) — ROAS "
                  f"{format_ratio(r['roas'])}, CPE {format_money(r['cpe_cents'])}"
                  for i, r in enumerate(report["rankings"], 1)]
    return "\n".join(lines) + "\n"


def campaign_report_json(store, campaign):
    return json.dumps(campaign_report_data(store, campaign), indent=2) + "\n"


def campaign_report_csv(store, campaign):
    report = campaign_report_data(store, campaign)
    out = io.StringIO()
    fields = ("assignment_id", "creator", "handle", "platform", "deliverable",
              "status", "due_date", "cost", "views", "engagements", "clicks",
              "orders", "revenue", "cpm", "cpe", "cpc", "cost_per_order",
              "roas", "post_url")
    writer = csv.DictWriter(out, fieldnames=fields)
    writer.writeheader()
    for r in report["assignments"]:
        writer.writerow({
            "assignment_id": r["assignment_id"], "creator": r["creator"],
            "handle": r["handle"], "platform": r["platform"],
            "deliverable": r["deliverable"], "status": r["status"],
            "due_date": r["due_date"], "cost": f"{r['cost_cents'] / 100:.2f}",
            "views": r["views"], "engagements": r["engagements"],
            "clicks": r["clicks"], "orders": r["orders"],
            "revenue": f"{r['revenue_cents'] / 100:.2f}",
            "cpm": "" if r["cpm_cents"] is None else f"{r['cpm_cents'] / 100:.2f}",
            "cpe": "" if r["cpe_cents"] is None else f"{r['cpe_cents'] / 100:.4f}",
            "cpc": "" if r["cpc_cents"] is None else f"{r['cpc_cents'] / 100:.4f}",
            "cost_per_order": "" if r["cost_per_order_cents"] is None
            else f"{r['cost_per_order_cents'] / 100:.2f}",
            "roas": "" if r["roas"] is None else f"{r['roas']:.4f}",
            "post_url": r["post_url"],
        })
    return out.getvalue()


def campaign_report_html(store, campaign):
    """Self-contained HTML: inline CSS, no JavaScript, no external assets."""
    report = campaign_report_data(store, campaign)
    esc = html.escape
    summary_rows = "".join(f"<tr><th>{esc(label)}</th><td>{esc(value)}</td></tr>"
                           for label, value in _summary_lines(report["summary"]))
    assignment_rows = "".join(
        f"<tr><td>{esc(r['creator'])} (@{esc(r['handle'])})</td>"
        f"<td>{esc(r['platform'])}</td><td>{esc(r['deliverable'])}</td>"
        f"<td>{esc(r['status'])}</td><td>{format_money(r['cost_cents'])}</td>"
        f"<td>{r['views']:,}</td><td>{format_money(r['cpm_cents'])}</td>"
        f"<td>{format_money(r['cpe_cents'])}</td>"
        f"<td>{format_ratio(r['roas'])}</td></tr>"
        for r in report["assignments"])
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Campaign report: {esc(campaign['name'])}</title>
<style>
body{{font-family:system-ui,sans-serif;margin:2rem auto;max-width:900px;
padding:0 1rem;color:#14213d;background:#f7f9fc}}
h1{{color:#0a1931}} table{{border-collapse:collapse;width:100%;
background:#fff;margin:1rem 0}} th,td{{border:1px solid #d7dee8;
padding:.45rem .6rem;text-align:left}} th{{background:#0a1931;color:#fff}}
.summary th{{width:220px}} .muted{{color:#5a6b82}}
</style></head><body>
<h1>Campaign report: {esc(campaign['name'])}</h1>
<p class="muted">Brand: {esc(campaign['brand'] or '—')} · Status:
{esc(campaign['status'])} · {esc(campaign['start_date'] or '?')} to
{esc(campaign['end_date'] or '?')}<br>Goal: {esc(campaign['goal'] or '—')}</p>
<h2>Summary</h2>
<table class="summary">{summary_rows}</table>
<h2>Assignments</h2>
<table><tr><th>Creator</th><th>Platform</th><th>Deliverable</th><th>Status</th>
<th>Cost</th><th>Views</th><th>CPM</th><th>CPE</th><th>ROAS</th></tr>
{assignment_rows}</table>
<p class="muted">Generated by Creator Outreach &amp; Campaign Manager.</p>
</body></html>
"""


def vetting_text(creator):
    result = vet_creator(creator)
    rate = result["fair_rate"]
    lines = [f"{creator['name']} (@{creator['handle']}, {creator['platform']})",
             f"Vetting score: {result['score']}/100 (grade {result['grade']})",
             "Reasons:"]
    lines += [f"  - {reason}" for reason in result["reasons"]]
    if result["risk_flags"]:
        lines.append("Risk flags:")
        lines += [f"  ! {flag}" for flag in result["risk_flags"]]
    lines += [f"Fair rate estimate: {format_money(rate['estimate_cents'])} "
              f"(range {format_money(rate['low_cents'])}–{format_money(rate['high_cents'])})",
              f"Quoted rate: {format_money(rate['quoted_cents'])} — {rate['verdict']}",
              f"Quoted CPM: {format_money(rate['quoted_cpm_cents'])} · "
              f"Quoted CPE: {format_money(rate['quoted_cpe_cents'])}"]
    return "\n".join(lines)
