import unittest
from datetime import date, timedelta

from creator_outreach.alerts import build_dashboard
from creator_outreach.models import (validate_assignment, validate_campaign,
                                     validate_creator)
from creator_outreach.performance import (assignment_performance,
                                          campaign_budget, campaign_performance,
                                          creator_rankings, metrics_summary)

TODAY = date(2026, 12, 29)


def assignment(**over):
    base = {"creator_id": 1, "campaign_id": 1, "deliverable": "reel",
            "fee_cents": 40000, "product_value_cents": 5000, "status": "paid",
            "metrics": {"views": 60000, "likes": 4200, "comments": 180,
                        "shares": 240, "saves": 380, "clicks": 900,
                        "orders": 45, "revenue_cents": 135000}}
    base.update(over)
    record = validate_assignment(base)
    record["id"] = over.get("id", 1)
    return record


class PerformanceTests(unittest.TestCase):
    def test_assignment_metrics_hand_checked(self):
        # cost $450, views 60k -> CPM $7.50; engagements 5,000 -> CPE $0.09;
        # clicks 900 -> CPC $0.50; orders 45 -> $10/order; ROAS 1350/450 = 3
        perf = assignment_performance(assignment())
        self.assertEqual(perf["cost_cents"], 45000)
        self.assertEqual(perf["engagements"], 5000)
        self.assertEqual(perf["cpm_cents"], 750)
        self.assertEqual(perf["cpe_cents"], 9)
        self.assertEqual(perf["cpc_cents"], 50)
        self.assertEqual(perf["cost_per_order_cents"], 1000)
        self.assertEqual(perf["roas"], 3.0)
        self.assertEqual(perf["roi_percent"], 200.0)
        self.assertAlmostEqual(perf["engagement_rate_percent"], 5000 / 600)

    def test_zero_denominators_are_none(self):
        perf = metrics_summary(10000, {"views": 0, "likes": 0, "comments": 0,
                                       "shares": 0, "saves": 0, "clicks": 0,
                                       "orders": 0, "revenue_cents": 0})
        self.assertIsNone(perf["cpm_cents"])
        self.assertIsNone(perf["cpe_cents"])
        self.assertEqual(perf["roas"], 0)

    def test_zero_cost_roas_none(self):
        self.assertIsNone(metrics_summary(0, {"revenue_cents": 500})["roas"])

    def test_campaign_budget_committed_spent_remaining(self):
        campaign = {"id": 1, "budget_cents": 350000}
        assignments = [assignment(id=1),
                       assignment(id=2, status="agreed", metrics={}),
                       assignment(id=3, status="cancelled")]
        budget = campaign_budget(campaign, assignments)
        self.assertEqual(budget["committed_cents"], 90000)
        self.assertEqual(budget["spent_cents"], 45000)
        self.assertEqual(budget["remaining_cents"], 260000)
        self.assertFalse(budget["over_budget"])

    def test_over_budget_detected(self):
        campaign = {"id": 1, "budget_cents": 40000}
        self.assertTrue(campaign_budget(campaign, [assignment()])["over_budget"])

    def test_unposted_assignments_excluded_from_roas(self):
        campaign = {"id": 1, "budget_cents": 350000}
        assignments = [assignment(id=1),
                       assignment(id=2, status="agreed", metrics={})]
        perf = campaign_performance(campaign, assignments)
        self.assertEqual(perf["roas"], 3.0)  # not dragged down by unposted
        self.assertEqual(perf["assignments"], 2)
        self.assertEqual(perf["live_posts"], 1)

    def test_creator_rankings_best_roas_first(self):
        creators = [{"id": 1, "name": "A", "handle": "a"},
                    {"id": 2, "name": "B", "handle": "b"}]
        weak = assignment(id=2, creator_id=2,
                          metrics={"views": 10000, "likes": 100, "comments": 0,
                                   "shares": 0, "saves": 0, "clicks": 10,
                                   "orders": 1, "revenue_cents": 45000})
        rows = creator_rankings(creators, [weak, assignment(id=1)])
        self.assertEqual([c["name"] for c, _ in rows], ["A", "B"])

    def test_rankings_skip_unmeasured_creators(self):
        creators = [{"id": 1, "name": "A", "handle": "a"}]
        rows = creator_rankings(creators,
                                [assignment(status="agreed", metrics={})])
        self.assertEqual(rows, [])


def make_data():
    def creator(cid, **over):
        base = {"name": f"C{cid}", "handle": f"c{cid}", "platform": "instagram"}
        base.update(over)
        record = validate_creator(base)
        record["id"] = cid
        return record

    def assign(aid, **over):
        base = {"creator_id": 1, "campaign_id": 1}
        base.update(over)
        record = validate_assignment(base)
        record["id"] = aid
        return record

    campaign = validate_campaign({"name": "Camp", "budget_cents": 10000})
    campaign["id"] = 1
    return {
        "creators": [
            creator(1, status="booked"),
            creator(2, status="booked"),  # booked, no assignment
            creator(3, status="contacted", outreach_count=1,
                    last_contacted=(TODAY - timedelta(days=4)).isoformat()),
        ],
        "campaigns": [campaign],
        "assignments": [
            assign(1, status="content-due",
                   due_date=(TODAY - timedelta(days=1)).isoformat()),
            assign(2, status="agreed",
                   due_date=(TODAY + timedelta(days=2)).isoformat()),
            assign(3, status="live", disclosure_required=True,
                   disclosure_confirmed=False,
                   usage_rights_expiry=(TODAY + timedelta(days=10)).isoformat(),
                   fee_cents=20000),
            assign(4, status="paid", disclosure_confirmed=True,
                   usage_rights_expiry=(TODAY + timedelta(days=60)).isoformat()),
            assign(5, status="cancelled",
                   due_date=(TODAY - timedelta(days=5)).isoformat()),
        ],
    }


class AlertTests(unittest.TestCase):
    def setUp(self):
        self.dash = build_dashboard(make_data(), TODAY)

    def test_pipeline_counts(self):
        self.assertEqual(self.dash["pipeline"]["booked"], 2)
        self.assertEqual(self.dash["pipeline"]["contacted"], 1)

    def test_follow_up_alert(self):
        self.assertEqual(len(self.dash["follow_ups_due"]), 1)
        self.assertEqual(self.dash["follow_ups_due"][0][1], "follow-up-1")

    def test_overdue_excludes_cancelled(self):
        self.assertEqual([a["id"] for a in self.dash["overdue"]], [1])

    def test_due_soon_within_3_days(self):
        self.assertEqual([a["id"] for a in self.dash["due_soon"]], [2])

    def test_missing_disclosure_on_live_post(self):
        self.assertEqual([a["id"] for a in self.dash["missing_disclosure"]], [3])

    def test_usage_rights_expiring_within_14_days(self):
        self.assertEqual([a["id"] for a in self.dash["usage_expiring"]], [3])

    def test_unpaid_live(self):
        self.assertEqual([a["id"] for a in self.dash["unpaid_live"]], [3])

    def test_over_budget_campaign(self):
        self.assertEqual(len(self.dash["over_budget_campaigns"]), 1)

    def test_booked_without_assignment(self):
        self.assertEqual([c["id"] for c in
                          self.dash["booked_without_assignment"]], [2])

    def test_expired_usage_rights_not_expiring_soon(self):
        data = make_data()
        data["assignments"][2]["usage_rights_expiry"] = \
            (TODAY - timedelta(days=1)).isoformat()
        dash = build_dashboard(data, TODAY)
        self.assertEqual(dash["usage_expiring"], [])


if __name__ == "__main__":
    unittest.main()
