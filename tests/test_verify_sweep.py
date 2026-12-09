import hashlib
from pathlib import Path
import re
import unittest

from verify_sweep import PLAN, START, STOP, verify

def fake_uart():
    """Synthetic test-only UART fixture, never written to project captures."""
    lines = ["boot chatter", START, "QNX 8.0.0 x86pc"]
    for r, p, work in PLAN:
        tag = f"{r}_{p}_{work}"
        lines += [f"BEGIN_RUN_{tag}", "# looplens-v1",
                  "# source=qnx8-probe", "# sysname=QNX", "# release=8.0.0",
                  "# machine=x86pc", "# clock=CLOCK_MONOTONIC",
                  "# clock_resolution_ns=1000000", "# qnx_tick_ns=1000000",
                  f"# period_ns={1000*p}", "# samples=500", f"# work_iterations={work}",
                  "seq,release_ns,wake_ns,finish_ns"]
        lines += [f"{i},{i*p*1000},{i*p*1000+9},{i*p*1000+10}" for i in range(500)]
        lines.append(f"END_RUN_{tag} STATUS_0")
    return ("\r\n".join(lines + [STOP, "post-boot chatter"])+"\r\n").encode()

class SweepTests(unittest.TestCase):
    def test_complete_synthetic_fixture(self):
        raw = fake_uart()
        result = verify(raw)
        self.assertEqual(result["evidence"], "declared-qnx8-unverified")
        self.assertEqual(result["uart_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(len(result["runs"]), 18)
        self.assertEqual(sum(r["samples"] for r in result["runs"]), 9000)

    def test_order_matches_local_boot_harness(self):
        path = Path(__file__).resolve().parents[1] / "vm-qnx8-vbox-sweep/local/snippets/post_start.looplens"
        if not path.exists():
            self.skipTest("local-only boot harness unavailable")
        harness = path.read_text(encoding="utf-8")
        starts = re.findall(r"echo BEGIN_RUN_(\d+)_(\d+)_(\d+)", harness)
        self.assertEqual(tuple(tuple(map(int, t)) for t in starts), PLAN)

    def test_bad_examples(self):
        raw = fake_uart()
        variations = [
            (STOP.encode(), b"invalid boundary", "sweep boundary"),
            (b"QNX 8.0.0 x86pc", b"Linux 8.0.0 x86pc", "uname evidence"),
            (b"BEGIN_RUN_1_1000_0", b"BEGIN_RUN_9_1000_0", "missing or out-of-order"),
            (b"END_RUN_1_1000_0 STATUS_0", b"END_RUN_1_1000_0 STATUS_2", "nonzero termination"),
            (b"# period_ns=1000000", b"# period_ns=2000000", "cadence"),
            (b"# work_iterations=0", b"# work_iterations=1000", "mismatched period"),
            (b"# qnx_tick_ns=1000000", b"# qnx_tick_ns=2000000", "target clock"),
            (b"0,0,9,10\r\n", b"", "reordered"),
            (b"QNX 8.0.0 x86pc", b"QNX 8.0.1 x86pc", "conflicts with uname"),
        ]
        for a, b, msg in variations:
            with self.subTest(msg=msg), self.assertRaisesRegex(ValueError, msg):
                verify(raw.replace(a, b, 1))

if __name__ == "__main__":
    unittest.main()
