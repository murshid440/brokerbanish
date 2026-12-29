import os,tempfile,unittest
from datetime import date
from pathlib import Path
from brokerbanish import BrokerBanishError,Tracker,add_months,get_broker,ico_pack,registry_warnings,render_letter,response_deadline,validate_registry
from brokerbanish.cli import main
from brokerbanish.core import tracker_csv
class Tests(unittest.TestCase):
    def test_registry_valid(self): self.assertEqual(validate_registry(),[])
    def test_deadline_clamp_and_roll(self):
        self.assertEqual(response_deadline(date(2027,1,31)),date(2027,3,1))
        self.assertEqual(response_deadline(date(2028,1,31)),date(2028,2,29))
        self.assertEqual(response_deadline(date(2026,8,31)),date(2026,9,30))
    def test_extension_three_months_total(self):
        self.assertEqual(response_deadline(date(2027,1,31),extended=True),date(2027,4,30))
    def test_letter_minimal_and_disclaimer(self):
        text=render_letter(get_broker("acxiom-uk"),name="Alex Example",email="alex@example.invalid")
        self.assertIn("Article 17",text); self.assertIn("Article 21(2)",text); self.assertNotIn("Before sending",text)
    def test_credit_marketing_letter_honest(self):
        text=render_letter(get_broker("experian-marketing"),name="Alex Example")
        self.assertIn("not asking you to erase an accurate credit file",text)
    def test_header_injection_stripped(self):
        text=render_letter(get_broker("acxiom-uk"),name="Alex\r\nBcc: victim@example.com")
        self.assertNotIn("\nBcc:",text)
    def test_demo_watermark(self):
        text=render_letter(get_broker("acxiom-uk"),name="Alex Example",demo=True)
        self.assertIn("DEMO — DO NOT SEND",text)
    def test_tracker_roundtrip_and_due(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"t.json"; tracker=Tracker(path)
            row=tracker.add("acxiom-uk",date(2026,1,31))
            self.assertEqual(row["deadline"],"2026-03-02")
            self.assertTrue(tracker.due(date(2026,3,3))[0]["overdue"])
            if os.name != 'nt':
                self.assertEqual(oct(path.stat().st_mode)[-3:], '600')
    def test_csv_formula_guard(self):
        self.assertIn("'=evil",tracker_csv([{"broker":"=evil","sent":"2026-01-01","status":"sent","extended":False,"deadline":"2026-02-01"}]))
    def test_ico_pack(self):
        text=ico_pack({"broker":"acxiom-uk","sent":"2026-01-01","deadline":"2026-02-02","status":"sent"})
        self.assertIn("never",text); self.assertIn("not legal advice",text)

    def test_same_broker_cases_outcome_by_id(self):
        with tempfile.TemporaryDirectory() as td:
            tracker=Tracker(Path(td)/"t.json")
            first=tracker.add("acxiom-uk",date(2026,1,5))
            second=tracker.add("acxiom-uk",date(2026,12,1))
            self.assertNotEqual(first["case_id"],second["case_id"])
            with self.assertRaises(BrokerBanishError):  # ambiguous broker shorthand
                tracker.update_outcome("erased",broker_id="acxiom-uk")
            done=tracker.update_outcome("erased",case_id=first["case_id"],
                                        outcome_date=date(2026,2,1))
            self.assertEqual(done["outcome_date"],"2026-02-01")
            rows={r["case_id"]:r for r in tracker.load()}
            self.assertEqual(rows[second["case_id"]]["status"],"sent")
            with self.assertRaises(BrokerBanishError):  # terminal overwrite
                tracker.update_outcome("refused",case_id=first["case_id"])
            fixed=tracker.update_outcome("partly-refused",case_id=first["case_id"],
                                         correct=True,reason="reply re-read")
            self.assertEqual(fixed["status"],"partly-refused")
            self.assertTrue(any(h["event"]=="outcome_corrected" for h in fixed["history"]))
    def test_deadline_from_receipt_and_identity(self):
        with tempfile.TemporaryDirectory() as td:
            tracker=Tracker(Path(td)/"t.json")
            row=tracker.add("acxiom-uk",date(2026,1,1))
            self.assertIn("provisional",row["deadline_basis"])
            row=tracker.update_case(row["case_id"],received=date(2026,1,10))
            self.assertEqual(row["deadline"],"2026-02-10")
            row=tracker.update_case(row["case_id"],identity_received=date(2026,1,20))
            self.assertEqual(row["deadline"],"2026-02-20")
            row=tracker.update_case(row["case_id"],extension_notice=date(2026,2,1))
            self.assertEqual(row["deadline"],"2026-04-20")
            with self.assertRaises(BrokerBanishError):  # late extension notice
                tracker.update_case(row["case_id"],extension_notice=date(2026,3,1))
    def test_ico_pack_warnings_and_missing(self):
        with tempfile.TemporaryDirectory() as td:
            tracker=Tracker(Path(td)/"t.json")
            row=tracker.add("acxiom-uk",date(2026,1,1),request="erasure",method="email")
            pack=ico_pack(row,today=date(2026,1,15))
            self.assertIn(row["case_id"],pack); self.assertIn("premature",pack)
            self.assertIn("complaint to the organisation",pack)
    def test_letter_ground_and_registry_warnings(self):
        text=render_letter(get_broker("acxiom-uk"),name="Alex Example",
                           ground="no-longer-necessary")
        self.assertIn("no longer necessary",text)
        self.assertTrue(any("not" in w and "verified" in w for w in registry_warnings()))
    def test_source_control_and_future_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            tracker=Tracker(Path(td)/"t.json")
            with self.assertRaises(BrokerBanishError):
                tracker.add("tps",date(2026,1,1))
            with self.assertRaises(BrokerBanishError):
                tracker.add("acxiom-uk",date(2099,1,1),today=date(2026,1,1))
    def test_letter_prompt_no_argv_pii(self):
        import io
        from unittest.mock import patch
        answers=iter(["Alex Example","alex@example.invalid",""])
        with patch("builtins.input",lambda prompt="": next(answers)), \
             patch("sys.stdout",io.StringIO()) as out, \
             patch("sys.stderr",io.StringIO()):
            self.assertEqual(main(["letter","acxiom-uk"]),0)
        self.assertIn("Alex Example",out.getvalue())
    def test_cli_demo_and_list(self):
        self.assertEqual(main(["demo"]),0); self.assertEqual(main(["list"]),0); self.assertEqual(main(["validate-registry"]),0)
if __name__=="__main__": unittest.main()
