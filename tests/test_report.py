from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from report import render_html

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "samples" / "synthetic.csv"

class ReportTests(unittest.TestCase):
    def test_disclosure_and_triage(self):
        html = render_html(FIXTURE)
        self.assertIn("Synthetic fixture: not QNX measurements", html)
        self.assertIn("Work window expired after start", html)
        self.assertIn("<strong>500</strong>", html)

    def test_empty_miss_details(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "capture.csv"
            p.write_text(FIXTURE.read_text().replace("12900,13200", "12900,13000")
                         .replace("13205,14500", "13205,14000"), encoding="utf-8")
            self.assertIn("No deadline misses", render_html(p))

    def test_prevents_overwriting_input(self):
        proc = subprocess.run([sys.executable, str(ROOT / "report.py"), str(FIXTURE), str(FIXTURE)],
                              text=True, capture_output=True)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("separate .html", proc.stderr)

if __name__ == "__main__":
    unittest.main()
