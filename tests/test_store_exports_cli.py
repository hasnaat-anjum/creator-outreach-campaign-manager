import contextlib
import io
import json
import os
import tempfile
import unittest

from creator_outreach.cli import main
from creator_outreach.demo import seed_demo
from creator_outreach.exports import (campaign_report_csv,
                                      campaign_report_html,
                                      campaign_report_json,
                                      campaign_report_markdown,
                                      export_creators_csv,
                                      import_creators_csv)
from creator_outreach.models import validate_creator
from creator_outreach.store import Store


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "data.json")

    def test_save_and_reload(self):
        store = Store(self.path)
        store.add("creator", validate_creator(
            {"name": "A", "handle": "a", "platform": "x"}))
        store.save()
        self.assertEqual(len(Store(self.path).data["creators"]), 1)

    def test_ids_increment(self):
        store = Store(self.path)
        first = store.add("creator", validate_creator(
            {"name": "A", "handle": "a", "platform": "x"}))
        second = store.add("creator", validate_creator(
            {"name": "B", "handle": "b", "platform": "x"}))
        self.assertEqual((first["id"], second["id"]), (1, 2))

    def test_backup_created_on_second_save(self):
        store = Store(self.path)
        store.save()
        store.save()
        self.assertTrue(os.path.exists(self.path + ".bak"))

    def test_corrupt_main_recovers_from_backup(self):
        store = Store(self.path)
        store.add("creator", validate_creator(
            {"name": "A", "handle": "a", "platform": "x"}))
        store.save()
        store.save()  # backup now holds the good copy
        with open(self.path, "w") as fh:
            fh.write("{not json")
        self.assertEqual(len(Store(self.path).data["creators"]), 1)

    def test_no_temp_files_left_behind(self):
        Store(self.path).save()
        self.assertEqual([f for f in os.listdir(self.dir)
                          if f.endswith(".tmp")], [])

    def test_find_creator_by_handle_and_id(self):
        store = Store(self.path)
        store.add("creator", validate_creator(
            {"name": "A", "handle": "alpha", "platform": "x"}))
        self.assertEqual(store.find_creator("@ALPHA")["id"], 1)
        self.assertEqual(store.find_creator("1")["handle"], "alpha")
        self.assertIsNone(store.find_creator("nobody"))

    def test_remove(self):
        store = Store(self.path)
        record = store.add("creator", validate_creator(
            {"name": "A", "handle": "a", "platform": "x"}))
        self.assertTrue(store.remove("creator", record["id"]))
        self.assertFalse(store.remove("creator", 99))


CSV_SAMPLE = """Creator Name,Username,Channel,Category,Subscribers,Average Views,ER %,Contact Email,Rate Per Post,Country
Maya Chen,@maya.glows,instagram,skincare,85000,42000,4.2,maya@example.com,400,Toronto
Maya Duplicate,maya.glows,instagram,skincare,85000,42000,4.2,,400,Toronto
Bad Row,badrow,myspace,fitness,100,10,1.0,,50,Nowhere
Diego Ramos,diegofitdaily,tiktok,fitness,210000,180000,6.1,diego@example.com,650,Austin
"""


class CsvTests(unittest.TestCase):
    def setUp(self):
        self.store = Store(os.path.join(tempfile.mkdtemp(), "d.json"))

    def test_import_with_aliases_dedup_and_row_errors(self):
        added, duplicates, errors = import_creators_csv(self.store, CSV_SAMPLE)
        self.assertEqual(len(added), 2)
        self.assertEqual(duplicates, 1)
        self.assertEqual(len(errors), 1)
        self.assertIn("row 4", errors[0])

    def test_import_maps_fields_and_money(self):
        added, _, _ = import_creators_csv(self.store, CSV_SAMPLE)
        maya = added[0]
        self.assertEqual(maya["handle"], "maya.glows")
        self.assertEqual(maya["followers"], 85000)
        self.assertEqual(maya["rate_cents"], 40000)
        self.assertEqual(maya["engagement_rate"], 4.2)

    def test_import_dedups_against_existing(self):
        import_creators_csv(self.store, CSV_SAMPLE)
        added, duplicates, _ = import_creators_csv(self.store, CSV_SAMPLE)
        self.assertEqual(len(added), 0)
        self.assertEqual(duplicates, 3)

    def test_import_requires_handle_and_platform(self):
        with self.assertRaises(ValueError):
            import_creators_csv(self.store, "Name,Email\nA,a@example.com\n")

    def test_export_round_trip(self):
        import_creators_csv(self.store, CSV_SAMPLE)
        text = export_creators_csv(self.store.data["creators"])
        fresh = Store(os.path.join(tempfile.mkdtemp(), "d.json"))
        added, _, errors = import_creators_csv(fresh, text)
        self.assertEqual(len(added), 2)
        self.assertEqual(errors, [])


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.store = Store(os.path.join(tempfile.mkdtemp(), "d.json"))
        seed_demo(self.store)
        self.campaign = self.store.data["campaigns"][0]

    def test_demo_shape(self):
        self.assertEqual(len(self.store.data["creators"]), 10)
        self.assertEqual(len(self.store.data["campaigns"]), 2)
        self.assertEqual(len(self.store.data["assignments"]), 8)

    def test_markdown_report_numbers(self):
        text = campaign_report_markdown(self.store, self.campaign)
        self.assertIn("Spring Glow Launch", text)
        self.assertIn("**ROAS:** 2.01x", text)
        self.assertIn("Maya Chen", text)

    def test_json_report_parses(self):
        data = json.loads(campaign_report_json(self.store, self.campaign))
        self.assertEqual(data["summary"]["views"], 210000)
        self.assertEqual(data["summary"]["revenue_cents"], 201000)

    def test_csv_report_rows(self):
        lines = campaign_report_csv(self.store, self.campaign).strip().splitlines()
        self.assertEqual(len(lines), 5)  # header + 4 assignments
        self.assertIn("maya.glows", lines[1])

    def test_html_report_self_contained(self):
        text = campaign_report_html(self.store, self.campaign)
        self.assertIn("<style>", text)
        self.assertNotIn("<script", text)
        self.assertNotIn("http://", text.replace("https://example.com", ""))
        self.assertIn("Spring Glow Launch", text)


class CliTests(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(tempfile.mkdtemp(), "d.json")

    def run_cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["--data", self.path, *argv])
        return code, out.getvalue()

    def test_demo_then_dashboard(self):
        code, _ = self.run_cli("demo")
        self.assertEqual(code, 0)
        code, out = self.run_cli("dashboard")
        self.assertEqual(code, 0)
        self.assertIn("Pipeline:", out)
        self.assertIn("Alerts", out)

    def test_demo_refuses_to_double_seed(self):
        self.run_cli("demo")
        code, _ = self.run_cli("demo")
        self.assertEqual(code, 1)

    def test_add_list_vet_creator(self):
        code, _ = self.run_cli("creators", "add", "--name", "Test",
                               "--handle", "testy", "--platform", "tiktok",
                               "--followers", "50000", "--avg-views", "40000",
                               "--engagement-rate", "6", "--rate", "300",
                               "--email", "t@example.com")
        self.assertEqual(code, 0)
        _, out = self.run_cli("creators", "list")
        self.assertIn("@testy", out)
        _, out = self.run_cli("creators", "vet", "testy")
        self.assertIn("Vetting score:", out)

    def test_unknown_creator_errors_cleanly(self):
        code, _ = self.run_cli("creators", "show", "ghost")
        self.assertEqual(code, 1)

    def test_full_workflow(self):
        self.run_cli("creators", "add", "--name", "Test", "--handle", "testy",
                     "--platform", "instagram", "--rate", "400")
        self.run_cli("campaigns", "add", "--name", "Launch", "--brand", "Acme",
                     "--budget", "2000")
        code, out = self.run_cli("assignments", "add", "--creator", "testy",
                                 "--campaign", "1", "--deliverable", "reel",
                                 "--fee", "400", "--product", "50")
        self.assertEqual(code, 0)
        code, out = self.run_cli("assignments", "metrics", "1", "--views",
                                 "60000", "--likes", "5000", "--revenue",
                                 "1350", "--status", "live")
        self.assertIn("ROAS 3.00x", out)
        _, out = self.run_cli("campaigns", "report", "1")
        self.assertIn("Launch", out)
        _, out = self.run_cli("outreach", "template", "pitch",
                              "--creator", "testy", "--campaign", "1")
        self.assertIn("Acme", out)
        code, out = self.run_cli("outreach", "mark-contacted", "testy")
        self.assertEqual(code, 0)
        _, out = self.run_cli("performance", "rankings")
        self.assertIn("Test", out)


if __name__ == "__main__":
    unittest.main()
