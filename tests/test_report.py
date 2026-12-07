from pathlib import Path
import re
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

    def test_deadline_boundary_and_ties(self):
        fixture = ("# looplens-v1\n# source=synthetic\n# period_ns=1000\n"
                   "# samples=3\nseq,release_ns,wake_ns,finish_ns\n"
                   "0,10000,10800,11000\n1,11000,12000,12001\n"
                   "2,12000,12001,13001\n")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "boundary.csv"
            p.write_text(fixture, encoding="utf-8")
            html = render_html(p)
        self.assertIn("Deadline misses<strong>2</strong>", html)
        self.assertIn("Longest miss streak<strong>2</strong>", html)
        self.assertIn("Worst overrun (ns)<strong>1</strong>", html)
        details = html.split("<h2>Worst deadline misses</h2>", 1)[1]
        details = details.split("<tbody>", 1)[1].split("</tbody>", 1)[0]
        rows = re.findall(r'<tr><th scope="row">(\d+)</th><td>([\d,]+)</td>'
                          r'<td>([\d,]+)</td>\s*<td>([\d,]+)</td><td>([^<]+)',
                          details)
        self.assertEqual([tuple(x.strip() for x in row) for row in rows], [
            ("1", "1,000", "1", "1", "Deadline reached before work started"),
            ("2", "1", "1,000", "1", "Work window expired after start"),
        ])

    def test_triage_sums_all_misses_not_just_top_twenty(self):
        header = ("# looplens-v1\n# source=synthetic\n# period_ns=1000\n"
                  "# samples=25\nseq,release_ns,wake_ns,finish_ns\n")
        body = []
        for i in range(25):
            release = i * 1000
            wake = release + (900 if i % 2 else 1000)
            body.append(f"{i},{release},{wake},{release+1001}")
        with tempfile.TemporaryDirectory() as d:
            cap = Path(d) / "mixed.csv"
            cap.write_text(header + "\n".join(body) + "\n", encoding="utf-8")
            html = render_html(cap)
        self.assertIn("Deadline misses<strong>25</strong>", html)
        self.assertIn("Started at/after deadline<strong>13</strong>", html)
        self.assertIn("Started before deadline<strong>12</strong>", html)
        self.assertIn("Showing 20 of 25 misses", html)

    def test_prevents_overwriting_input(self):
        proc = subprocess.run([sys.executable, str(ROOT / "report.py"), str(FIXTURE), str(FIXTURE)],
                              text=True, capture_output=True)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("separate .html", proc.stderr)

if __name__ == "__main__":
    unittest.main()
