import unittest
from datetime import date, timedelta

from creator_outreach.models import validate_creator
from creator_outreach.outreach import (follow_up_due, follow_ups_due,
                                       mark_contacted, render_template)
from creator_outreach.vetting import fair_rate, grade_for, vet_creator

TODAY = date(2026, 12, 29)


def creator(**over):
    base = {"name": "Maya Chen", "handle": "maya.glows", "platform": "instagram",
            "niche": "skincare", "followers": 85000, "avg_views": 42000,
            "engagement_rate": 4.2, "email": "maya@example.com",
            "rate_cents": 40000, "location": "Toronto", "tags": ["skincare"]}
    base.update(over)
    return validate_creator(base)


class VettingTests(unittest.TestCase):
    def test_healthy_creator_scores_well(self):
        result = vet_creator(creator())
        self.assertGreaterEqual(result["score"], 70)
        self.assertIn(result["grade"], ("A", "B"))
        self.assertEqual(result["risk_flags"], [])

    def test_bought_followers_flagged(self):
        result = vet_creator(creator(followers=920000, avg_views=9000,
                                     engagement_rate=0.3, rate_cents=250000))
        self.assertLess(result["score"], 40)
        self.assertEqual(result["grade"], "F")
        self.assertTrue(any("bought" in f for f in result["risk_flags"]))

    def test_missing_email_flagged_and_scored(self):
        with_email = vet_creator(creator())["score"]
        without = vet_creator(creator(email=""))
        self.assertEqual(with_email - without["score"], 10)
        self.assertTrue(any("no email" in f for f in without["risk_flags"]))

    def test_reasons_explain_every_component(self):
        self.assertEqual(len(vet_creator(creator())["reasons"]), 5)

    def test_score_clamped_0_100(self):
        result = vet_creator(creator(engagement_rate=20, avg_views=200000))
        self.assertLessEqual(result["score"], 100)

    def test_unusually_high_engagement_flagged(self):
        result = vet_creator(creator(engagement_rate=18))
        self.assertTrue(any("unusually high" in f for f in result["risk_flags"]))

    def test_grade_boundaries(self):
        self.assertEqual([grade_for(s) for s in (85, 70, 55, 40, 39)],
                         ["A", "B", "C", "D", "F"])

    def test_low_views_ratio_flagged(self):
        result = vet_creator(creator(followers=500000, avg_views=5000,
                                     engagement_rate=3.0))
        self.assertTrue(any("inactive or bought" in f
                            for f in result["risk_flags"]))


class FairRateTests(unittest.TestCase):
    def test_estimate_maths(self):
        # 42k views, IG base CPM $10, ER 4.2 vs 3.0 benchmark = 1.4x factor
        # 42 * 1000 cents * 1.4 = 58,800 cents
        rate = fair_rate(creator())
        self.assertEqual(rate["estimate_cents"], 58800)
        self.assertEqual(rate["low_cents"], 41160)
        self.assertEqual(rate["high_cents"], 82320)

    def test_underpriced_verdict(self):
        self.assertEqual(fair_rate(creator())["verdict"], "underpriced")

    def test_fair_verdict(self):
        self.assertEqual(fair_rate(creator(rate_cents=60000))["verdict"], "fair")

    def test_overpriced_verdict(self):
        self.assertEqual(fair_rate(creator(rate_cents=200000))["verdict"],
                         "overpriced")

    def test_no_rate_is_unknown(self):
        rate = fair_rate(creator(rate_cents=0))
        self.assertEqual(rate["verdict"], "unknown")
        self.assertIsNone(rate["quoted_cpm_cents"])

    def test_quoted_cpm_and_cpe(self):
        rate = fair_rate(creator())
        self.assertAlmostEqual(rate["quoted_cpm_cents"], 40000 * 1000 / 42000)
        # engagements = 85,000 * 4.2% = 3,570
        self.assertAlmostEqual(rate["quoted_cpe_cents"], 40000 / 3570)

    def test_views_estimated_from_followers(self):
        rate = fair_rate(creator(avg_views=0))
        self.assertEqual(rate["expected_views"], int(85000 * 0.30))

    def test_engagement_factor_clamped(self):
        low = fair_rate(creator(engagement_rate=0.1))["estimate_cents"]
        floor = fair_rate(creator(engagement_rate=0))["estimate_cents"]
        self.assertEqual(low, floor)  # both hit the 0.5 floor


class OutreachTests(unittest.TestCase):
    def contacted(self, days_ago, sends=1, status="contacted"):
        return creator(status=status, outreach_count=sends,
                       last_contacted=(TODAY - timedelta(days=days_ago)).isoformat())

    def test_pitch_merge_fields(self):
        text = render_template("pitch", creator(),
                               {"name": "Spring Glow", "brand": "Lumière"})
        self.assertIn("Maya Chen", text)
        self.assertIn("@maya.glows", text)
        self.assertIn("Lumière", text)
        self.assertIn("$400.00", text)
        self.assertNotIn("{creator_name}", text)

    def test_all_templates_render(self):
        for name in ("pitch", "follow-up-1", "follow-up-2"):
            self.assertIn("Maya", render_template(name, creator()))

    def test_unknown_template_rejected(self):
        with self.assertRaises(ValueError):
            render_template("spam", creator())

    def test_mark_contacted_from_prospect(self):
        c = creator(status="prospect")
        mark_contacted(c, TODAY)
        self.assertEqual(c["status"], "contacted")
        self.assertEqual(c["last_contacted"], "2026-12-29")
        self.assertEqual(c["outreach_count"], 1)

    def test_mark_contacted_keeps_booked_status(self):
        c = creator(status="booked")
        mark_contacted(c, TODAY)
        self.assertEqual(c["status"], "booked")

    def test_follow_up_1_at_3_days(self):
        self.assertEqual(follow_up_due(self.contacted(3), TODAY), "follow-up-1")

    def test_no_follow_up_at_2_days(self):
        self.assertIsNone(follow_up_due(self.contacted(2), TODAY))

    def test_follow_up_2_at_7_days(self):
        self.assertEqual(follow_up_due(self.contacted(7), TODAY), "follow-up-2")

    def test_suggest_ghosted_at_14_days(self):
        self.assertEqual(follow_up_due(self.contacted(14), TODAY),
                         "suggest-ghosted")

    def test_second_send_follow_up_2_after_4_more_days(self):
        self.assertEqual(follow_up_due(self.contacted(4, sends=2), TODAY),
                         "follow-up-2")

    def test_third_send_ghosted_after_7_more_days(self):
        self.assertEqual(follow_up_due(self.contacted(7, sends=3), TODAY),
                         "suggest-ghosted")

    def test_replied_creator_needs_no_follow_up(self):
        self.assertIsNone(follow_up_due(self.contacted(30, status="replied"),
                                        TODAY))

    def test_follow_ups_due_list(self):
        due = follow_ups_due([self.contacted(3), creator(status="prospect")],
                             TODAY)
        self.assertEqual(len(due), 1)


if __name__ == "__main__":
    unittest.main()
