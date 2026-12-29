"""Command-line interface.

Usage: python3 -m creator_outreach [--data FILE] <command> ...

Money arguments are in dollars (250, 250.50, $250) and stored as cents.
"""
import argparse
import json
import sys
from datetime import date

from .alerts import alert_count, build_dashboard
from .demo import seed_demo
from .exports import (campaign_report_csv, campaign_report_html,
                      campaign_report_json, campaign_report_markdown,
                      export_creators_csv, import_creators_csv, vetting_text)
from .models import (ASSIGNMENT_STATUSES, CAMPAIGN_STATUSES, DELIVERABLE_TYPES,
                     METRIC_FIELDS, PIPELINE_STATUSES, PLATFORMS,
                     validate_assignment, validate_campaign, validate_creator)
from .money import format_money, format_percent, format_ratio, parse_money
from .outreach import TEMPLATE_NAMES, follow_ups_due, mark_contacted, render_template
from .performance import (assignment_cost, assignment_performance,
                          campaign_budget, campaign_performance,
                          creator_performance, creator_rankings)
from .store import Store
from .vetting import fair_rate, vet_creator

DEFAULT_DATA = "creator-outreach.json"


def _creator_line(c):
    return (f"#{c['id']} {c['name']} (@{c['handle']}, {c['platform']}) "
            f"{c['niche'] or '-'} · {c['followers']:,} followers · "
            f"ER {c['engagement_rate']:.2f}% · rate {format_money(c['rate_cents'])} "
            f"· {c['status']}")


def _need_creator(store, ref):
    creator = store.find_creator(ref)
    if not creator:
        raise ValueError(f"no creator found for {ref!r} (use an id or @handle)")
    return creator


def _need(store, kind, record_id):
    record = store.get(kind, record_id)
    if not record:
        raise ValueError(f"no {kind} with id {record_id}")
    return record


def _write_output(text, path):
    if path:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        print(f"Wrote {path}")
    else:
        print(text, end="" if text.endswith("\n") else "\n")


# -- command handlers -------------------------------------------------------

def cmd_demo(store, args):
    if store.data["creators"] and not args.force:
        raise ValueError("data file already has creators; use a fresh --data "
                         "file or pass --force to add demo data anyway")
    counts = seed_demo(store)
    store.save()
    print(f"Demo data seeded: {counts['creators']} creators, "
          f"{counts['campaigns']} campaigns, {counts['assignments']} assignments.")
    print("Try: dashboard · creators list · creators vet maya.glows · "
          "campaigns report 1")


def cmd_dashboard(store, args):
    dash = build_dashboard(store.data)
    creators, campaigns = dash["creators_by_id"], dash["campaigns_by_id"]
    print(f"Dashboard — {dash['today']}")
    print(f"Creators: {dash['counts']['creators']} · Campaigns: "
          f"{dash['counts']['campaigns']} · Assignments: {dash['counts']['assignments']}")
    print("Pipeline: " + " · ".join(f"{s} {n}" for s, n in dash["pipeline"].items()))
    print(f"\nAlerts ({alert_count(dash)}):")

    def assignment_label(a):
        c = creators.get(a["creator_id"], {})
        camp = campaigns.get(a["campaign_id"], {})
        return (f"#{a['id']} {c.get('name', '?')} {a['deliverable']} for "
                f"{camp.get('name', '?')} (due {a['due_date'] or '-'}, {a['status']})")

    for creator, action in dash["follow_ups_due"]:
        print(f"  [follow-up] {creator['name']} (@{creator['handle']}) — {action} "
              f"(last contacted {creator['last_contacted']})")
    for a in dash["overdue"]:
        print(f"  [overdue] {assignment_label(a)}")
    for a in dash["due_soon"]:
        print(f"  [due soon] {assignment_label(a)}")
    for a in dash["missing_disclosure"]:
        print(f"  [disclosure] {assignment_label(a)} — live without confirmed #ad disclosure")
    for a in dash["usage_expiring"]:
        print(f"  [usage rights] {assignment_label(a)} — rights expire {a['usage_rights_expiry']}")
    for a in dash["unpaid_live"]:
        print(f"  [unpaid] {assignment_label(a)} — live, fee {format_money(assignment_cost(a))} unpaid")
    for camp in dash["over_budget_campaigns"]:
        budget = campaign_budget(camp, store.data["assignments"])
        print(f"  [over budget] {camp['name']} — committed "
              f"{format_money(budget['committed_cents'])} of {format_money(budget['budget_cents'])}")
    for c in dash["booked_without_assignment"]:
        print(f"  [booked, no assignment] {c['name']} (@{c['handle']})")
    if not alert_count(dash):
        print("  none — all clear")


def cmd_creators(store, args):
    action = args.action
    if action == "add":
        creator = store.add("creator", validate_creator({
            "name": args.name, "handle": args.handle, "platform": args.platform,
            "niche": args.niche, "followers": args.followers,
            "avg_views": args.avg_views, "engagement_rate": args.engagement_rate,
            "email": args.email,
            "rate_cents": parse_money(args.rate) if args.rate else 0,
            "location": args.location, "tags": args.tags or [],
            "status": args.status, "notes": args.notes}))
        store.save()
        print("Added " + _creator_line(creator))
    elif action == "list":
        rows = store.data["creators"]
        if args.status:
            rows = [c for c in rows if c["status"] == args.status]
        if args.platform:
            rows = [c for c in rows if c["platform"] == args.platform]
        if args.search:
            needle = args.search.lower()
            rows = [c for c in rows if needle in
                    (c["name"] + c["handle"] + c["niche"]).lower()]
        for c in rows:
            print(_creator_line(c))
        print(f"{len(rows)} creator(s)")
    elif action == "show":
        c = _need_creator(store, args.ref)
        for key, value in c.items():
            print(f"{key}: {format_money(value) if key == 'rate_cents' else value}")
        print(vetting_text(c))
    elif action == "edit":
        c = _need_creator(store, args.ref)
        updates = {}
        for field in ("name", "handle", "platform", "niche", "followers",
                      "avg_views", "engagement_rate", "email", "location",
                      "status", "notes"):
            value = getattr(args, field)
            if value is not None:
                updates[field] = value
        if args.rate is not None:
            updates["rate_cents"] = parse_money(args.rate)
        if args.tags is not None:
            updates["tags"] = args.tags
        merged = {**c, **updates}
        c.update(validate_creator(merged))
        store.save()
        print("Updated " + _creator_line(c))
    elif action == "remove":
        c = _need_creator(store, args.ref)
        store.remove("creator", c["id"])
        store.save()
        print(f"Removed {c['name']} (@{c['handle']})")
    elif action == "vet":
        print(vetting_text(_need_creator(store, args.ref)))
    elif action == "rate":
        c = _need_creator(store, args.ref)
        rate = fair_rate(c)
        print(f"{c['name']} (@{c['handle']}, {c['platform']})")
        print(f"Expected views: {rate['expected_views']:,}")
        print(f"Fair rate estimate: {format_money(rate['estimate_cents'])} "
              f"(range {format_money(rate['low_cents'])}–{format_money(rate['high_cents'])})")
        print(f"Quoted: {format_money(rate['quoted_cents'])} — {rate['verdict']}")
        print(f"Quoted CPM: {format_money(rate['quoted_cpm_cents'])} "
              f"(benchmark {format_money(rate['benchmark_cpm_cents'])}) · "
              f"CPE: {format_money(rate['quoted_cpe_cents'])}")
    elif action == "import":
        with open(args.file, encoding="utf-8-sig") as fh:
            added, duplicates, errors = import_creators_csv(store, fh.read())
        store.save()
        print(f"Imported {len(added)} creator(s), skipped {duplicates} "
              f"duplicate(s), {len(errors)} row error(s).")
        for error in errors:
            print(f"  {error}")
    elif action == "export":
        _write_output(export_creators_csv(store.data["creators"]), args.output)


def cmd_campaigns(store, args):
    if args.action == "add":
        campaign = store.add("campaign", validate_campaign({
            "name": args.name, "brand": args.brand,
            "budget_cents": parse_money(args.budget) if args.budget else 0,
            "start_date": args.start, "end_date": args.end,
            "goal": args.goal, "status": args.status}))
        store.save()
        print(f"Added campaign #{campaign['id']} {campaign['name']} "
              f"(budget {format_money(campaign['budget_cents'])})")
    elif args.action == "list":
        for camp in store.data["campaigns"]:
            budget = campaign_budget(camp, store.data["assignments"])
            print(f"#{camp['id']} {camp['name']} ({camp['brand'] or '-'}) "
                  f"{camp['status']} · budget {format_money(budget['budget_cents'])} · "
                  f"committed {format_money(budget['committed_cents'])} · "
                  f"spent {format_money(budget['spent_cents'])} · "
                  f"remaining {format_money(budget['remaining_cents'])}")
    elif args.action == "show":
        camp = _need(store, "campaign", args.id)
        perf = campaign_performance(camp, store.data["assignments"])
        print(f"#{camp['id']} {camp['name']} — {camp['brand']} ({camp['status']})")
        print(f"{camp['start_date'] or '?'} to {camp['end_date'] or '?'} · Goal: {camp['goal'] or '-'}")
        print(f"Budget {format_money(perf['budget_cents'])} · committed "
              f"{format_money(perf['committed_cents'])} · spent {format_money(perf['spent_cents'])} "
              f"· remaining {format_money(perf['remaining_cents'])}")
        print(f"Views {perf['views']:,} · engagements {perf['engagements']:,} · "
              f"clicks {perf['clicks']:,} · orders {perf['orders']:,}")
        print(f"CPM {format_money(perf['cpm_cents'])} · CPE {format_money(perf['cpe_cents'])} · "
              f"CPC {format_money(perf['cpc_cents'])} · cost/order "
              f"{format_money(perf['cost_per_order_cents'])} · ROAS {format_ratio(perf['roas'])} · "
              f"ROI {format_percent(perf['roi_percent'])}")
    elif args.action == "report":
        camp = _need(store, "campaign", args.id)
        builders = {"markdown": campaign_report_markdown, "json": campaign_report_json,
                    "csv": campaign_report_csv, "html": campaign_report_html}
        _write_output(builders[args.format](store, camp), args.output)


def cmd_assignments(store, args):
    if args.action == "add":
        creator = _need_creator(store, args.creator)
        campaign = _need(store, "campaign", args.campaign)
        assignment = store.add("assignment", validate_assignment({
            "creator_id": creator["id"], "campaign_id": campaign["id"],
            "deliverable": args.deliverable, "due_date": args.due,
            "fee_cents": parse_money(args.fee) if args.fee else 0,
            "product_value_cents": parse_money(args.product) if args.product else 0,
            "usage_rights_expiry": args.usage_expiry,
            "disclosure_required": not args.no_disclosure,
            "status": args.status}))
        store.save()
        print(f"Added assignment #{assignment['id']}: {creator['name']} "
              f"{assignment['deliverable']} for {campaign['name']} "
              f"(cost {format_money(assignment_cost(assignment))}, due {assignment['due_date'] or '-'})")
    elif args.action == "list":
        creators = {c["id"]: c for c in store.data["creators"]}
        campaigns = {c["id"]: c for c in store.data["campaigns"]}
        for a in store.data["assignments"]:
            if args.campaign and a["campaign_id"] != args.campaign:
                continue
            if args.status and a["status"] != args.status:
                continue
            c = creators.get(a["creator_id"], {})
            print(f"#{a['id']} {c.get('name', '?')} {a['deliverable']} · "
                  f"{campaigns.get(a['campaign_id'], {}).get('name', '?')} · "
                  f"due {a['due_date'] or '-'} · {a['status']} · "
                  f"cost {format_money(assignment_cost(a))}")
    elif args.action == "show":
        a = _need(store, "assignment", args.id)
        perf = assignment_performance(a)
        for key, value in a.items():
            print(f"{key}: {value}")
        print(f"cost: {format_money(perf['cost_cents'])} · CPM {format_money(perf['cpm_cents'])} · "
              f"CPE {format_money(perf['cpe_cents'])} · CPC {format_money(perf['cpc_cents'])} · "
              f"cost/order {format_money(perf['cost_per_order_cents'])} · "
              f"ROAS {format_ratio(perf['roas'])} · ER {format_percent(perf['engagement_rate_percent'])}")
    elif args.action == "update":
        a = _need(store, "assignment", args.id)
        if args.status:
            a["status"] = args.status
        if args.post_url is not None:
            a["post_url"] = args.post_url
        if args.disclosure_confirmed:
            a["disclosure_confirmed"] = True
        if args.due:
            a["due_date"] = args.due
        a.update(validate_assignment(a))
        store.save()
        print(f"Assignment #{a['id']} updated: status {a['status']}, "
              f"disclosure confirmed: {a['disclosure_confirmed']}")
    elif args.action == "metrics":
        a = _need(store, "assignment", args.id)
        for field in METRIC_FIELDS:
            value = getattr(args, field)
            if value is not None:
                a["metrics"][field] = (parse_money(value)
                                       if field == "revenue_cents" else value)
        if args.status:
            a["status"] = args.status
        a.update(validate_assignment(a))
        store.save()
        perf = assignment_performance(a)
        print(f"Metrics saved for assignment #{a['id']}: views {perf['views']:,}, "
              f"engagements {perf['engagements']:,}, CPM {format_money(perf['cpm_cents'])}, "
              f"CPE {format_money(perf['cpe_cents'])}, ROAS {format_ratio(perf['roas'])}")


def cmd_outreach(store, args):
    if args.action == "template":
        creator = _need_creator(store, args.creator)
        campaign = _need(store, "campaign", args.campaign) if args.campaign else None
        print(render_template(args.name, creator, campaign,
                              your_name=args.your_name))
    elif args.action == "mark-contacted":
        creator = _need_creator(store, args.creator)
        on = date.fromisoformat(args.date) if args.date else None
        mark_contacted(creator, on)
        store.save()
        print(f"Marked {creator['name']} contacted on {creator['last_contacted']} "
              f"(send #{creator['outreach_count']}, status {creator['status']})")
    elif args.action == "follow-ups":
        due = follow_ups_due(store.data["creators"])
        if not due:
            print("No follow-ups due today.")
        for creator, action in due:
            print(f"{creator['name']} (@{creator['handle']}) — {action} "
                  f"(last contacted {creator['last_contacted']})")


def cmd_performance(store, args):
    if args.action == "rankings":
        rows = creator_rankings(store.data["creators"], store.data["assignments"])
        if not rows:
            print("No measured assignments yet — record metrics first.")
        for i, (creator, perf) in enumerate(rows, 1):
            print(f"{i}. {creator['name']} (@{creator['handle']}) — ROAS "
                  f"{format_ratio(perf['roas'])}, CPE {format_money(perf['cpe_cents'])}, "
                  f"CPM {format_money(perf['cpm_cents'])}, views {perf['views']:,}")
    elif args.action == "creator":
        creator = _need_creator(store, args.ref)
        perf = creator_performance(creator, store.data["assignments"])
        print(f"{creator['name']}: {perf['assignments']} assignment(s), cost "
              f"{format_money(perf['cost_cents'])}, views {perf['views']:,}, "
              f"CPM {format_money(perf['cpm_cents'])}, CPE {format_money(perf['cpe_cents'])}, "
              f"ROAS {format_ratio(perf['roas'])}")
    elif args.action == "campaign":
        args.action = "show"
        cmd_campaigns(store, args)


def build_parser():
    parser = argparse.ArgumentParser(
        prog="creator_outreach",
        description="Creator Outreach & Campaign Manager — run influencer/UGC "
                    "campaigns without a spreadsheet or a $49+/mo platform.")
    parser.add_argument("--data", default=DEFAULT_DATA,
                        help=f"JSON data file (default {DEFAULT_DATA})")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("demo", help="seed realistic demo data")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_demo)

    p = sub.add_parser("dashboard", help="pipeline counts + today's alerts")
    p.set_defaults(func=cmd_dashboard)

    p = sub.add_parser("creators", help="manage creators")
    csub = p.add_subparsers(dest="action", required=True)
    q = csub.add_parser("add")
    q.add_argument("--name", required=True)
    q.add_argument("--handle", required=True)
    q.add_argument("--platform", required=True, choices=PLATFORMS)
    q.add_argument("--niche", default="")
    q.add_argument("--followers", type=int, default=0)
    q.add_argument("--avg-views", type=int, default=0)
    q.add_argument("--engagement-rate", type=float, default=0)
    q.add_argument("--email", default="")
    q.add_argument("--rate", default="", help="rate per post in dollars, e.g. 250")
    q.add_argument("--location", default="")
    q.add_argument("--tags", default="")
    q.add_argument("--status", default="prospect", choices=PIPELINE_STATUSES)
    q.add_argument("--notes", default="")
    q = csub.add_parser("list")
    q.add_argument("--status", choices=PIPELINE_STATUSES)
    q.add_argument("--platform", choices=PLATFORMS)
    q.add_argument("--search", default="")
    for name in ("show", "remove", "vet", "rate"):
        q = csub.add_parser(name)
        q.add_argument("ref", help="creator id or @handle")
    q = csub.add_parser("edit")
    q.add_argument("ref")
    for field in ("name", "handle", "niche", "email", "location", "notes", "tags"):
        q.add_argument(f"--{field}")
    q.add_argument("--platform", choices=PLATFORMS)
    q.add_argument("--status", choices=PIPELINE_STATUSES)
    q.add_argument("--followers", type=int)
    q.add_argument("--avg-views", type=int)
    q.add_argument("--engagement-rate", type=float)
    q.add_argument("--rate")
    q = csub.add_parser("import", help="import creators from CSV")
    q.add_argument("file")
    q = csub.add_parser("export", help="export creators to CSV")
    q.add_argument("--output", "-o")
    p.set_defaults(func=cmd_creators)

    p = sub.add_parser("campaigns", help="manage campaigns")
    csub = p.add_subparsers(dest="action", required=True)
    q = csub.add_parser("add")
    q.add_argument("--name", required=True)
    q.add_argument("--brand", default="")
    q.add_argument("--budget", default="", help="budget in dollars")
    q.add_argument("--start", default="")
    q.add_argument("--end", default="")
    q.add_argument("--goal", default="")
    q.add_argument("--status", default="planned", choices=CAMPAIGN_STATUSES)
    csub.add_parser("list")
    q = csub.add_parser("show")
    q.add_argument("id", type=int)
    q = csub.add_parser("report")
    q.add_argument("id", type=int)
    q.add_argument("--format", default="markdown",
                   choices=("markdown", "json", "csv", "html"))
    q.add_argument("--output", "-o")
    p.set_defaults(func=cmd_campaigns)

    p = sub.add_parser("assignments", help="creator x campaign deliverables")
    asub = p.add_subparsers(dest="action", required=True)
    q = asub.add_parser("add")
    q.add_argument("--creator", required=True, help="creator id or @handle")
    q.add_argument("--campaign", required=True, type=int)
    q.add_argument("--deliverable", default="post", choices=DELIVERABLE_TYPES)
    q.add_argument("--due", default="")
    q.add_argument("--fee", default="", help="fee in dollars")
    q.add_argument("--product", default="", help="product value in dollars")
    q.add_argument("--usage-expiry", default="")
    q.add_argument("--no-disclosure", action="store_true")
    q.add_argument("--status", default="agreed", choices=ASSIGNMENT_STATUSES)
    q = asub.add_parser("list")
    q.add_argument("--campaign", type=int)
    q.add_argument("--status", choices=ASSIGNMENT_STATUSES)
    q = asub.add_parser("show")
    q.add_argument("id", type=int)
    q = asub.add_parser("update")
    q.add_argument("id", type=int)
    q.add_argument("--status", choices=ASSIGNMENT_STATUSES)
    q.add_argument("--post-url")
    q.add_argument("--due")
    q.add_argument("--disclosure-confirmed", action="store_true")
    q = asub.add_parser("metrics", help="record post metrics")
    q.add_argument("id", type=int)
    for field in ("views", "likes", "comments", "shares", "saves",
                  "clicks", "orders"):
        q.add_argument(f"--{field}", type=int)
    q.add_argument("--revenue", dest="revenue_cents",
                   help="revenue in dollars, e.g. 1350")
    q.add_argument("--status", choices=ASSIGNMENT_STATUSES)
    p.set_defaults(func=cmd_assignments)

    p = sub.add_parser("outreach", help="pitch templates + follow-ups")
    osub = p.add_subparsers(dest="action", required=True)
    q = osub.add_parser("template")
    q.add_argument("name", choices=TEMPLATE_NAMES)
    q.add_argument("--creator", required=True)
    q.add_argument("--campaign", type=int)
    q.add_argument("--your-name", default="Hasnaat Anjum")
    q = osub.add_parser("mark-contacted")
    q.add_argument("creator")
    q.add_argument("--date", default="")
    osub.add_parser("follow-ups")
    p.set_defaults(func=cmd_outreach)

    p = sub.add_parser("performance", help="CPM/CPE/ROAS rankings")
    psub = p.add_subparsers(dest="action", required=True)
    psub.add_parser("rankings")
    q = psub.add_parser("creator")
    q.add_argument("ref")
    q = psub.add_parser("campaign")
    q.add_argument("id", type=int)
    p.set_defaults(func=cmd_performance)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        store = Store(args.data)
        args.func(store, args)
    except (ValueError, FileNotFoundError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
