"""Render an offline, dependency-free LoopLens HTML report."""
import argparse
import csv
from html import escape
import sys
from pathlib import Path

from looplens import analyze_capture, read_capture

def render_html(capture):
    metadata, period, samples = read_capture(capture)
    summary = analyze_capture(metadata, period, samples)
    basis = max(period, max(end - release for release, _, end in samples))
    cutoff = 100 * period / basis
    evidence = summary["evidence"]
    note = ("Synthetic fixture: not QNX measurements." if evidence == "synthetic" else
            "Declared QNX OS 8 metadata only. Confirm origin with the raw capture and target recording.")
    misses = [(i, start - start_at, end - start) for i, (start_at, start, end) in enumerate(samples)
              if end - start_at > period]
    before_start = sum(late >= period for _, late, _ in misses)
    after_start = len(misses) - before_start
    top = sorted(misses, key=lambda row: (-(row[1] + row[2]), row[0]))[:20]
    lines = []
    for i, late, work in top:
        if late >= period:
            finding = "Deadline reached before work started"
        else:
            finding = "Work window expired after start"
        overrun = late + work - period
        lines.append(f"""<tr><th scope="row">{i}</th><td>{late:,}</td><td>{work:,}</td>
<td>{overrun:,}</td><td>{finding}
<div class="bar" aria-hidden="true">
<div class="late" style="width:{100*late/basis:.6f}%"></div>
<div class="work" style="width:{100*work/basis:.6f}%"></div>
<div class="deadline" style="left:{cutoff:.6f}%"></div></div></td></tr>""")
    rows = "".join(lines) or '<tr><td colspan="5">No deadline misses in this capture.</td></tr>'
    metrics = "".join(f"<tr><th scope='row'>{label}</th><td>{summary[key]['p50']:,}</td>"
                      f"<td>{summary[key]['p95']:,}</td><td>{summary[key]['p99']:,}</td>"
                      f"<td>{summary[key]['max']:,}</td></tr>"
                      for key, label in (("start_lateness_ns", "Start lateness"),
                                         ("wall_work_ns", "Work wall time"),
                                         ("response_ns", "Total response")))
    tick = ("Requested period is shorter than the reported QNX tick." if summary["period_below_qnx_tick"]
            else "No sub-tick warning." if summary["period_below_qnx_tick"] is False
            else "No QNX tick available for this capture.")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>LoopLens timing report</title>
<style>
*{{box-sizing:border-box}} body{{background:#f5f8fb;color:#162536;font:1rem/1.5 system-ui,sans-serif;margin:0}}
main{{max-width:68rem;margin:auto;padding:clamp(1rem,4vw,3rem)}} h1{{font-size:clamp(2rem,5vw,3.5rem);margin:0}}
h2{{margin-bottom:.5rem}} .tag{{font-weight:bold;letter-spacing:.07em;text-transform:uppercase}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(9rem,1fr));gap:.8rem}}
.card,section,aside{{background:white;border:1px solid #c9d5e0;border-radius:.75rem;padding:1rem}}
section,aside{{margin-top:1rem}} strong{{display:block;font-size:1.45rem}}
.scroll{{overflow:auto}} table{{border-collapse:collapse;width:100%;min-width:35rem}} th,td{{padding:.5rem;text-align:left;border-bottom:1px solid #c9d5e0}}
.bar{{position:relative;height:.65rem;width:100%;background:#e5ecf2;display:flex;margin-top:.4rem}}
.late{{background:#3673b1}} .work{{background:#a24d13}} .deadline{{position:absolute;top:-2px;bottom:-2px;border-left:2px solid #111}}
small{{display:block;margin-top:1rem}} code{{overflow-wrap:anywhere}}
</style></head><body><main><header>
<p class="tag">QNX LoopLens · offline analysis</p><h1>Control-loop timing</h1>
<p>Capture <code>{escape(capture.name)}</code></p></header>
<aside><b>Evidence: {escape(evidence)}</b><br>{note}</aside>
<section><h2>At a glance</h2><div class="grid">
<div class="card">Samples<strong>{summary["samples"]:,}</strong></div>
<div class="card">Period (ns)<strong>{period:,}</strong></div>
<div class="card">Deadline misses<strong>{summary["deadline_misses"]:,}</strong></div>
<div class="card">Started at/after deadline<strong>{before_start:,}</strong></div>
<div class="card">Started before deadline<strong>{after_start:,}</strong></div>
<div class="card">Longest miss streak<strong>{summary["consecutive_misses_max"]:,}</strong></div>
<div class="card">Worst overrun (ns)<strong>{summary["worst_overrun_ns"]:,}</strong></div>
</div><p>{tick}</p></section>
<section><h2>Timing distribution (ns)</h2><div class="scroll"><table>
<thead><tr><th>Metric</th><th>p50</th><th>p95</th><th>p99</th><th>Max</th></tr></thead>
<tbody>{metrics}</tbody></table></div></section>
<section><h2>Worst deadline misses</h2><p>Showing {len(top):,} of {len(misses):,} misses by overrun; ties shown in sequence order. Blue = start lateness; orange = work wall time; black mark = deadline. All bars use one scale.</p>
<div class="scroll"><table><thead><tr><th>Seq</th><th>Late (ns)</th><th>Work (ns)</th><th>Overrun (ns)</th><th>Triage</th></tr></thead><tbody>{rows}</tbody></table></div>
<small>Work wall time can include preemption and interruption. This report identifies where time elapsed, not root cause.</small></section>
</main></body></html>"""

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("capture", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args(argv)
    if args.capture.resolve() == args.output.resolve() or args.output.suffix.lower() != ".html":
        p.error("choose a separate .html output path")
    try:
        args.output.write_text(render_html(args.capture), encoding="utf-8")
    except (OSError, ValueError, csv.Error) as exc:
        p.exit(2, f"Unable to render report: {exc}\n")
    print(args.output)
    return 0

if __name__ == "__main__":
    sys.exit(main())
