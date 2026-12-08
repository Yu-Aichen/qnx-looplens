import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from looplens import analyze, stats

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "samples" / "synthetic.csv"

class LoopLensTests(unittest.TestCase):
    def edited(self, old, new):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "capture.csv"
        path.write_text(FIXTURE.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
        return path

    def test_metrics_and_exact_deadline_is_not_miss(self):
        result = analyze(FIXTURE)
        self.assertEqual(result["evidence"], "synthetic")
        self.assertEqual(result["deadline_misses"], 2)
        self.assertEqual(result["consecutive_misses_max"], 2)
        self.assertEqual(result["minimum_slack_ns"], -500)
        self.assertEqual(result["first_miss_seq"], 2)
        self.assertEqual(result["worst_miss_seq"], 3)
        self.assertEqual(result["worst_overrun_ns"], 500)
        self.assertEqual(result["start_lateness_ns"]["p50"], 300)

    def test_nearest_rank(self):
        self.assertEqual(stats(list(range(1, 101))), {"min": 1, "p50": 50, "p95": 95, "p99": 99, "max": 100})

    def test_truncation(self):
        with self.assertRaisesRegex(ValueError, "truncated"):
            analyze(self.edited("4,14000,14500,14600\n", ""))

    def test_reordered_sample(self):
        with self.assertRaisesRegex(ValueError, "reordered"):
            analyze(self.edited("2,12000", "3,12000"))

    def test_timestamp_order(self):
        with self.assertRaisesRegex(ValueError, "timestamps"):
            analyze(self.edited("0,10000,10100", "0,10000,9999"))

    def test_fixed_cadence(self):
        with self.assertRaisesRegex(ValueError, "cadence"):
            analyze(self.edited("1,11000", "1,11001"))

    def test_single_thread_cannot_overlap(self):
        with self.assertRaisesRegex(ValueError, "overlaps"):
            analyze(self.edited("4,14000,14500", "4,14000,14499"))

    def test_fabricated_platform_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "QNX OS 8 runtime metadata"):
            analyze(self.edited("source=synthetic", "source=qnx8-probe\n# sysname=Linux\n# release=8.0"))

    def test_well_formed_platform_metadata_is_not_attestation(self):
        data = self.edited("source=synthetic",
                           "source=qnx8-probe\n# sysname=QNX\n# release=8.0\n"
                           "# machine=x86_64\n# clock=CLOCK_MONOTONIC\n# clock_resolution_ns=1\n# qnx_tick_ns=1001")
        self.assertEqual(analyze(data)["evidence"], "declared-qnx8-unverified")
        self.assertTrue(analyze(data)["period_below_qnx_tick"])

    def test_probe_parameters_and_synthetic_compatibility(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "capture.csv"
            limits = [(999,1), (1501,1), (1_000_001_000,1), (1_000_000_000,121)]
            cases = [(p, n, "qnx8-probe", False) for p, n in limits]
            cases += [(p, n, "synthetic", True) for p, n in limits]
            cases += [(1_000,1,"qnx8-probe",True), (1_000_000_000,120,"qnx8-probe",True)]
            for period, count, source, valid in cases:
                with self.subTest(period=period, count=count, source=source):
                    rows = [f"{i},{i*period},{i*period},{i*period}" for i in range(count)]
                    header = [
                        "# looplens-v1", f"# source={source}", f"# period_ns={period}",
                        f"# samples={count}", "# sysname=QNX", "# release=8.0",
                        "# machine=x86_64", "# clock=CLOCK_MONOTONIC",
                        "# clock_resolution_ns=1", "# qnx_tick_ns=1000",
                        "seq,release_ns,wake_ns,finish_ns",
                    ]
                    path.write_text("\n".join(header + rows) + "\n", encoding="utf-8")
                    if valid:
                        expected = "synthetic" if source == "synthetic" else "declared-qnx8-unverified"
                        self.assertEqual(analyze(path)["evidence"], expected)
                    else:
                        with self.assertRaisesRegex(ValueError, "bundled QNX probe limits"):
                            analyze(path)

    def test_cli(self):
        for opts, expected_rc in [([], 0), (["--fail-on-miss"], 1)]:
            p = subprocess.run([sys.executable, str(ROOT / "looplens.py"), str(FIXTURE), *opts],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, expected_rc, p.stderr)
            self.assertEqual(json.loads(p.stdout)["samples"], 5)

    def test_cli_invalid(self):
        p = subprocess.run([sys.executable, str(ROOT / "looplens.py"), str(FIXTURE.with_name("missing.csv"))],
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)
        self.assertTrue(p.stderr.startswith("Invalid capture:"))

if __name__ == "__main__":
    unittest.main()
