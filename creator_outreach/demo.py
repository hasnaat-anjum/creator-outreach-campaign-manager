"""Realistic demo data: 10 creators, 2 campaigns, 8 assignments.

Dates are relative to today so the dashboard alerts (follow-ups due,
overdue deliverables, expiring usage rights) always have something real
to show. Money figures are chosen round so the headline metrics can be
verified by hand — e.g. Maya's reel costs $450, got 60,000 views
(CPM $7.50) and $1,350 revenue (ROAS 3.00x).
"""
from datetime import date, timedelta

from .models import validate_assignment, validate_campaign, validate_creator


def _days(today, offset):
    return (today + timedelta(days=offset)).isoformat()


def seed_demo(store, today=None):
    today = today or date.today()
    creators = [
        # name, handle, platform, niche, followers, views, ER%, email,
        # rate $, location, tags, status, last-contacted offset, sends
        ("Maya Chen", "maya.glows", "instagram", "skincare", 85000, 42000, 4.2,
         "maya@example.com", 400, "Toronto, Canada", ["skincare", "ugc"], "booked", -20, 2),
        ("Diego Ramos", "diegofitdaily", "tiktok", "fitness", 210000, 180000, 6.1,
         "diego@example.com", 650, "Austin, USA", ["fitness", "home-workout"], "booked", -18, 1),
        ("Sara Iqbal", "sara.eats", "instagram", "food", 46000, 15000, 3.8,
         "sara@example.com", 220, "Lahore, Pakistan", ["food", "recipes"], "negotiating", -2, 2),
        ("Tom Becker", "tombeckertech", "youtube", "tech reviews", 320000, 95000, 4.6,
         "tom@example.com", 1800, "Berlin, Germany", ["tech", "gadgets"], "replied", -1, 1),
        ("Aisha Bello", "aisha.styles", "tiktok", "fashion", 128000, 140000, 7.4,
         "aisha@example.com", 500, "London, UK", ["fashion", "haul"], "booked", -15, 1),
        ("Ken Watanabe", "kenbuilds", "youtube", "DIY", 54000, 21000, 3.1,
         "", 350, "Osaka, Japan", ["diy"], "contacted", -4, 1),
        ("Lena Fischer", "lena.mindful", "linkedin", "productivity", 28000, 4200, 2.6,
         "lena@example.com", 300, "Munich, Germany", ["productivity", "b2b"], "contacted", -8, 1),
        ("Omar Haddad", "omar.travels", "instagram", "travel", 920000, 9000, 0.3,
         "omar@example.com", 2500, "Dubai, UAE", ["travel"], "prospect", None, 0),
        ("Priya Nair", "priya.codes", "x", "developer tools", 39000, 8500, 1.9,
         "priya@example.com", 180, "Bangalore, India", ["devtools"], "booked", -12, 1),
        ("Jonas Lind", "jonas.outdoors", "facebook", "outdoors", 67000, 6800, 1.2,
         "jonas@example.com", 200, "Oslo, Norway", ["outdoors", "camping"], "booked", -25, 3),
    ]
    ids = {}
    for (name, handle, platform, niche, followers, views, er, email, rate,
         location, tags, status, contacted, sends) in creators:
        record = store.add("creator", validate_creator({
            "name": name, "handle": handle, "platform": platform,
            "niche": niche, "followers": followers, "avg_views": views,
            "engagement_rate": er, "email": email, "rate_cents": rate * 100,
            "location": location, "tags": tags, "status": status,
            "last_contacted": _days(today, contacted) if contacted is not None else "",
            "outreach_count": sends,
        }))
        ids[handle] = record["id"]

    glow = store.add("campaign", validate_campaign({
        "name": "Spring Glow Launch", "brand": "Lumière Skincare",
        "budget_cents": 3500_00, "start_date": _days(today, -14),
        "end_date": _days(today, 16),
        "goal": "Drive first orders for the vitamin C serum",
        "status": "active"}))
    fitness = store.add("campaign", validate_campaign({
        "name": "January Fitness Push", "brand": "PulseFit App",
        "budget_cents": 1200_00, "start_date": _days(today, -7),
        "end_date": _days(today, 23),
        "goal": "App installs from fitness creators", "status": "active"}))

    # creator, campaign, deliverable, due offset, fee $, product $, usage
    # expiry offset, disclosure confirmed, status, metrics
    assignments = [
        ("maya.glows", glow, "reel", -6, 400, 50, 10, True, "paid",
         {"views": 60000, "likes": 4200, "comments": 180, "shares": 240,
          "saves": 380, "clicks": 900, "orders": 45, "revenue_cents": 1350_00}),
        ("aisha.styles", glow, "video", -3, 500, 50, 60, False, "live",
         {"views": 150000, "likes": 9800, "comments": 420, "shares": 610,
          "saves": 170, "clicks": 1100, "orders": 22, "revenue_cents": 660_00}),
        ("sara.eats", glow, "story", 2, 220, 30, 30, False, "content-due", {}),
        ("tombeckertech", glow, "video", -1, 1800, 0, 90, False, "submitted", {}),
        ("diegofitdaily", fitness, "video", -4, 650, 0, 45, True, "paid",
         {"views": 200000, "likes": 15000, "comments": 600, "shares": 900,
          "saves": 500, "clicks": 2400, "orders": 120, "revenue_cents": 1800_00}),
        ("priya.codes", fitness, "post", 1, 180, 0, 30, False, "agreed", {}),
        ("lena.mindful", fitness, "post", -2, 300, 0, 30, False, "content-due", {}),
        ("maya.glows", fitness, "ugc", 5, 350, 50, 90, False, "agreed", {}),
    ]
    for (handle, campaign, deliverable, due, fee, product, usage,
         disclosed, status, metrics) in assignments:
        store.add("assignment", validate_assignment({
            "creator_id": ids[handle], "campaign_id": campaign["id"],
            "deliverable": deliverable, "due_date": _days(today, due),
            "fee_cents": fee * 100, "product_value_cents": product * 100,
            "usage_rights_expiry": _days(today, usage),
            "disclosure_required": True, "disclosure_confirmed": disclosed,
            "status": status,
            "post_url": f"https://example.com/{handle}/post" if status in ("live", "paid") else "",
            "metrics": metrics,
        }))
    return {"creators": len(creators), "campaigns": 2,
            "assignments": len(assignments)}
