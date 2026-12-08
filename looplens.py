"""Analyze periodic control-loop captures; requires Python 3.10+ only."""
import argparse
import csv
import json
import sys
from pathlib import Path

FIELDS = "seq,release_ns,wake_ns,finish_ns"
SOURCES = {"qnx8-probe", "synthetic"}

def nat(text):
    if not text or not text.isascii() or not text.isdecimal():
        raise ValueError(f"expected a nonnegative integer, got {text!r}")
    return int(text)

def read_capture(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        if stream.readline().rstrip("\r\n") != "# looplens-v1":
            raise ValueError("missing # looplens-v1 header")
        meta = {}
        for line in stream:
            if not line.startswith("# "):
                if line.rstrip("\r\n") != FIELDS:
                    raise ValueError("unexpected CSV columns")
                break
            key, sep, value = line[2:].rstrip("\r\n").partition("=")
            if not sep or not key or not value or key in meta:
                raise ValueError("malformed or duplicate metadata")
            meta[key] = value
        else:
            raise ValueError("missing CSV header")
        source = meta.get("source")
        if source not in SOURCES:
            raise ValueError("unknown or missing source")
        period = nat(meta.get("period_ns", ""))
        count = nat(meta.get("samples", ""))
        if period == 0 or not 1 <= count <= 100000:
            raise ValueError("period must be positive; samples must be 1..100000")
        if source == "qnx8-probe":
            if not 1_000 <= period <= 1_000_000_000 or period % 1_000 or period * count > 120_000_000_000:
                raise ValueError("declared period or duration is outside the bundled QNX probe limits")
            if (meta.get("sysname") != "QNX"
                    or meta.get("release", "").split(".")[0] != "8"
                    or meta.get("clock") != "CLOCK_MONOTONIC"
                    or not meta.get("machine")):
                raise ValueError("missing QNX OS 8 runtime metadata")
            if not nat(meta.get("clock_resolution_ns", "")) or not nat(meta.get("qnx_tick_ns", "")):
                raise ValueError("invalid clock resolution or QNX tick")
        rows = []
        for raw in csv.reader(stream, strict=True):
            if len(raw) != 4 or len(rows) >= count:
                raise ValueError("invalid CSV row width or extra samples")
            seq, release, wake, finish = map(nat, raw)
            if seq != len(rows):
                raise ValueError(f"missing, duplicate, or reordered sample at index {len(rows)}")
            if (rows and release != rows[-1][0] + period) or not release <= wake <= finish:
                raise ValueError(f"invalid release cadence or timestamps at sample {seq}")
            if rows and wake < rows[-1][2]:
                raise ValueError(f"serial loop overlaps at sample {seq}")
            rows.append((release, wake, finish))
        if len(rows) != count:
            raise ValueError(f"truncated capture: expected {count}, got {len(rows)}")
    return meta, period, rows

def stats(values):
    data = sorted(values)
    def nearest_rank(p):
        return data[(len(data) * p + 99) // 100 - 1]
    return {"min": data[0], "p50": nearest_rank(50), "p95": nearest_rank(95),
            "p99": nearest_rank(99), "max": data[-1]}

def analyze(path):
    return analyze_capture(*read_capture(path))

def analyze_capture(meta, period, rows):
    latency = [wake - release for release, wake, _ in rows]
    wall_work = [finish - wake for _, wake, finish in rows]
    response = [finish - release for release, _, finish in rows]
    misses = [i for i, elapsed in enumerate(response) if elapsed > period]
    longest = run = 0
    for i, item in enumerate(response):
        if item > period:
            run += 1
            longest = max(run, longest)
        else:
            run = 0
    worst = max(misses, key=response.__getitem__) if misses else None
    return {"evidence": "synthetic" if meta["source"] == "synthetic" else "declared-qnx8-unverified",
            "metadata": meta, "samples": len(rows), "period_ns": period,
            "period_below_qnx_tick": (period < int(meta["qnx_tick_ns"])) if meta["source"] == "qnx8-probe" else None,
            "start_lateness_ns": stats(latency), "wall_work_ns": stats(wall_work),
            "response_ns": stats(response), "minimum_slack_ns": period - max(response),
            "deadline_misses": len(misses), "consecutive_misses_max": longest,
            "first_miss_seq": misses[0] if misses else None, "worst_miss_seq": worst,
            "worst_overrun_ns": response[worst] - period if worst is not None else 0}

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--fail-on-miss", action="store_true", help="exit 1 if any deadline misses")
    args = parser.parse_args(argv)
    try:
        report = analyze(args.capture)
    except (ValueError, OSError, csv.Error) as exc:
        parser.exit(2, f"Invalid capture: {exc}\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return int(args.fail_on_miss and report["deadline_misses"] > 0)

if __name__ == "__main__":
    sys.exit(main())
