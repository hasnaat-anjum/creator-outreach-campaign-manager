import unittest

from creator_outreach.models import (validate_assignment, validate_campaign,
                                     validate_creator)
from creator_outreach.money import format_money, parse_money


def creator(**over):
    base = {"name": "Test Creator", "handle": "@testy", "platform": "instagram",
            "niche": "fitness", "followers": 50000, "avg_views": 15000,
            "engagement_rate": 3.5, "email": "t@example.com",
            "rate_cents": 30000, "location": "Lahore", "tags": ["fitness"]}
    base.update(over)
    return validate_creator(base)


class MoneyTests(unittest.TestCase):
    def test_parse_plain_dollars(self):
        self.assertEqual(parse_money("250"), 25000)

    def test_parse_dollar_and_cents(self):
        self.assertEqual(parse_money("$250.50"), 25050)

    def test_parse_thousands_separator(self):
        self.assertEqual(parse_money("$1,234.56"), 123456)

    def test_parse_one_decimal(self):
        self.assertEqual(parse_money("10.5"), 1050)

    def test_parse_int_is_dollars(self):
        self.assertEqual(parse_money(7), 700)

    def test_parse_rejects_garbage(self):
        with self.assertRaises(ValueError):
            parse_money("lots")

    def test_parse_rejects_negative(self):
        with self.assertRaises(ValueError):
            parse_money("-5")

    def test_parse_rejects_three_decimals(self):
        with self.assertRaises(ValueError):
            parse_money("1.234")

    def test_format_money(self):
        self.assertEqual(format_money(123456), "$1,234.56")

    def test_format_money_zero_and_none(self):
        self.assertEqual(format_money(0), "$0.00")
        self.assertEqual(format_money(None), "n/a")

    def test_format_money_negative(self):
        self.assertEqual(format_money(-5050), "-$50.50")

    def test_round_trip(self):
        self.assertEqual(parse_money(format_money(98765)), 98765)


class CreatorValidationTests(unittest.TestCase):
    def test_valid_creator_strips_at_sign(self):
        self.assertEqual(creator()["handle"], "testy")

    def test_defaults(self):
        c = validate_creator({"name": "A", "handle": "a", "platform": "x"})
        self.assertEqual(c["status"], "prospect")
        self.assertEqual(c["rate_cents"], 0)
        self.assertEqual(c["tags"], [])

    def test_missing_name(self):
        with self.assertRaises(ValueError):
            creator(name="  ")

    def test_missing_handle(self):
        with self.assertRaises(ValueError):
            creator(handle="@")

    def test_bad_platform(self):
        with self.assertRaises(ValueError):
            creator(platform="myspace")

    def test_platform_case_insensitive(self):
        self.assertEqual(creator(platform="TikTok")["platform"], "tiktok")

    def test_bad_email(self):
        with self.assertRaises(ValueError):
            creator(email="not-an-email")

    def test_empty_email_allowed(self):
        self.assertEqual(creator(email="")["email"], "")

    def test_negative_followers(self):
        with self.assertRaises(ValueError):
            creator(followers=-1)

    def test_followers_with_commas(self):
        self.assertEqual(creator(followers="50,000")["followers"], 50000)

    def test_engagement_over_100(self):
        with self.assertRaises(ValueError):
            creator(engagement_rate=101)

    def test_engagement_percent_string(self):
        self.assertEqual(creator(engagement_rate="4.5%")["engagement_rate"], 4.5)

    def test_bad_status(self):
        with self.assertRaises(ValueError):
            creator(status="maybe")

    def test_bad_last_contacted(self):
        with self.assertRaises(ValueError):
            creator(last_contacted="29-12-2026")

    def test_tags_from_string(self):
        self.assertEqual(creator(tags="a; b, c")["tags"], ["a", "b", "c"])


class CampaignAssignmentValidationTests(unittest.TestCase):
    def test_campaign_end_before_start(self):
        with self.assertRaises(ValueError):
            validate_campaign({"name": "C", "start_date": "2026-02-01",
                               "end_date": "2026-01-01"})

    def test_campaign_defaults(self):
        c = validate_campaign({"name": "C"})
        self.assertEqual(c["status"], "planned")
        self.assertEqual(c["budget_cents"], 0)

    def test_campaign_bad_status(self):
        with self.assertRaises(ValueError):
            validate_campaign({"name": "C", "status": "running"})

    def test_assignment_defaults(self):
        a = validate_assignment({"creator_id": 1, "campaign_id": 2})
        self.assertEqual(a["status"], "agreed")
        self.assertTrue(a["disclosure_required"])
        self.assertEqual(a["metrics"]["views"], 0)

    def test_assignment_requires_ids(self):
        with self.assertRaises(ValueError):
            validate_assignment({"campaign_id": 2})

    def test_assignment_bad_deliverable(self):
        with self.assertRaises(ValueError):
            validate_assignment({"creator_id": 1, "campaign_id": 2,
                                 "deliverable": "billboard"})

    def test_assignment_unknown_metric(self):
        with self.assertRaises(ValueError):
            validate_assignment({"creator_id": 1, "campaign_id": 2,
                                 "metrics": {"vibes": 10}})

    def test_assignment_negative_metric(self):
        with self.assertRaises(ValueError):
            validate_assignment({"creator_id": 1, "campaign_id": 2,
                                 "metrics": {"views": -5}})


if __name__ == "__main__":
    unittest.main()
