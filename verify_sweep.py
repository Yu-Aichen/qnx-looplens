"""Read-only verifier for the 18-run LoopLens UART sweep harness."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

from looplens import analyze

START = "LOOPLENS_QNX8_SWEEP_BEGIN"
STOP = "LOOPLENS_QNX8_SWEEP_END"
PLAN = (
    (1,1000,0), (1,2000,1000), (1,5000,0), (1,1000,1000), (1,2000,0), (1,5000,1000),
    (2,2000,0), (2,5000,1000), (2,1000,0), (2,2000,1000), (2,5000,0), (2,1000,1000),
    (3,5000,0), (3,1000,1000), (3,2000,0), (3,5000,1000), (3,1000,0), (3,2000,1000),
)
UNAME = re.compile(r"(?:QNX 8\.[^ ]* [^ ]+|QNX [^ ]+ 8\.[^ ]*)")
INVARIANTS = ("sysname", "release", "machine", "clock", "clock_resolution_ns", "qnx_tick_ns")

def verify(raw):
    lines = raw.decode("utf-8", errors="replace").splitlines()
    if lines.count(START) != 1 or lines.count(STOP) != 1:
        raise ValueError("missing or repeated sweep boundary")
    a, b = lines.index(START), lines.index(STOP)
    if a + 1 >= b or not UNAME.fullmatch(lines[a+1]):
        raise ValueError("missing QNX OS 8 uname evidence")
    uname_os = lines[a+1].split()[1:]
    i = a + 2
    signature = None
    reports = []
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "capture.csv"
        for rep, period_us, work in PLAN:
            tag = f"RUN_{rep}_{period_us}_{work}"
            if i >= b or lines[i] != f"BEGIN_{tag}":
                raise ValueError(f"missing or out-of-order {tag}")
            start = i + 1
            i = start
            while i < b and not lines[i].startswith(("BEGIN_RUN_", "END_RUN_")):
                i += 1
            if i >= b or lines[i] != f"END_{tag} STATUS_0":
                raise ValueError(f"missing, mismatched, or nonzero termination in {tag}")
            path.write_text("\n".join(lines[start:i]) + "\n", encoding="utf-8")
            try:
                report = analyze(path)
            except (ValueError, csv.Error) as exc:
                raise ValueError(f"{tag}: {exc}") from exc
            i += 1
            m = report["metadata"]
            if (report["evidence"] != "declared-qnx8-unverified"
                    or report["samples"] != 500 or report["period_ns"] != period_us * 1000
                    or m.get("work_iterations") != str(work)):
                raise ValueError(f"mismatched period, work, source or sample count in {tag}")
            if m["release"] not in uname_os or m["machine"] not in uname_os:
                raise ValueError(f"capture metadata conflicts with uname in {tag}")
            current = tuple(m[k] for k in INVARIANTS)
            if signature and current != signature:
                raise ValueError(f"unmatched target clock or OS metadata in {tag}")
            signature = current
            reports.append(dict(run=rep, period_us=period_us, iterations=work, **report))
    if i != b:
        raise ValueError("extra content after the planned runs")
    return {"evidence": "declared-qnx8-unverified", "uart_sha256": hashlib.sha256(raw).hexdigest(),
            "runs": reports}

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("uart", type=Path)
    args = p.parse_args(argv)
    try:
        report = verify(args.uart.read_bytes())
    except (ValueError, OSError) as exc:
        p.exit(2, f"Sweep rejected: {exc}\n")
    print(json.dumps(report, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())
