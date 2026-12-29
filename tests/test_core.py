import os,tempfile,unittest
from datetime import date
from pathlib import Path
from brokerbanish import Tracker,add_months,get_broker,ico_pack,render_letter,response_deadline,validate_registry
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
    def test_cli_demo_and_list(self):
        self.assertEqual(main(["demo"]),0); self.assertEqual(main(["list"]),0); self.assertEqual(main(["validate-registry"]),0)
if __name__=="__main__": unittest.main()
