# QNX OS 8 18-Run Matched Sweep Results (Local VirtualBox VM Bench)

> **Evidence label:** `declared-qnx8-unverified` (local VirtualBox x86-64 VM bench only).  
> **Scope limit:** These measurements come from a QNX OS 8.0.0 x86-64 guest running on a Windows host in VirtualBox (headless). They are affected by host OS scheduling, hypervisor descheduling, and virtualized timer resolution, and **must not** be presented as physical robot timings, bare-metal QNX performance bounds, real-time certification, or independent third-party attestation.

## 1. Execution & Verification Chain

- **Build source:** `vm-qnx8-vbox-sweep` built via official QNX SDP 8 (`mkqnximage --clean --build --noprompt`), embedding `looplens_probe_x86_64` (SHA-256 `F15052AC2212176A24094FD1068DA8C9DE6B4F56BD6153F8788DD214AD55C915`) and unmodified `local/snippets/post_start.looplens`.
- **Isolated VM:** Separate VirtualBox VM `LoopLens-QNX8-Sweep` (2 vCPUs, 1 GB RAM, `nic1=none`, `uart1=0x03f8,4` `16550A`), run via `VBoxManage startvm "LoopLens-QNX8-Sweep" --type headless` and powered off immediately after `LOOPLENS_QNX8_SWEEP_END` flushed (~93.6 s total boot + sweep + 115200 bps UART capture).
- **First-run baseline isolation:** Existing `LoopLens-QNX8` VM (`saved`), `vm-qnx8-vbox/looplens-serial.txt` (SHA-256 `3026F9DB94679A4FC45A1AF663CACCF5053378FC54FBE86EAE7F7E57929AA34E`), `build-qnx8/first-vm-captures/`, and `build-qnx8/BASELINE-CHAIN.md` were left completely untouched.
- **Raw UART capture:** `build-qnx8/sweep-captures/looplens-sweep-uart.txt` (`363,351` bytes)
  - **Raw UART SHA-256:** `DB49BE3B7AE4A8A98A9F7F142C62577C4FEE1D2A2607ECF3EDE205721A7E02E7`
- **Independent verifier:** Unmodified `python -B verify_sweep.py build-qnx8/sweep-captures/looplens-sweep-uart.txt`
  - **Exit code:** `0`
  - **Verified JSON output:** `build-qnx8/sweep-captures/sweep-verified.json`
  - **Static comparison HTML (offline, zero JS):** `build-qnx8/sweep-captures/sweep-comparison.html` (links to all 18 per-run `report.py` HTML reports and extracted CSVs under `build-qnx8/sweep-captures/runs/`).
- **Target invariant metadata across all 18 runs:**
  - `uname -srm`: `QNX 8.0.0 x86pc`
  - `source`: `qnx8-probe`
  - `clock`: `CLOCK_MONOTONIC`
  - `clock_resolution_ns`: `1,000,000` (1 ms)
  - `qnx_tick_ns`: `1,000,000` (1 ms)
  - `period_below_qnx_tick`: `false` for all 18 runs (1 ms, 2 ms, 5 ms >= 1 ms tick)
  - All 18 runs exited with `STATUS_0` and produced exactly `500` contiguous samples (`9,000` samples total after a 100-sample 5 ms warm-up).

## 2. High-Level Diagnostic Finding

Across all **9,000 samples** (18 counterbalanced runs):

- **Total deadline misses:** `3,183 / 9,000` (`35.37%`)
- **Deadline reached before work started (`start_lateness >= period`):** `3,181 / 3,183` (`99.94%`)
- **Work window expired after start (`start_lateness < period` and `response > period`):** `2 / 3,183` (`0.06%`, both at 1 ms with 1,000 work iterations: 1 sample in rep 2, 1 sample in rep 3)

What LoopLens cleanly demonstrates on this QNX OS 8 VM bench:

1. **Clean separation of work wall time vs. start lateness:**
   - Idle runs (`work=0`) show median (`p50`) work wall time of `40–411 ns` (`p95`: `441–931 ns`).
   - Loaded runs (`work=1000`) show tight, reproducible median (`p50`) work wall time of `2,224–2,534 ns` (`p95`: `2,544–3,355 ns`) — a consistent `~2.0–2.3 µs` compute signature.
2. **Start lateness dominates every single condition on this VM:**
   - Even at a `5 ms` period (5× the reported 1 ms QNX tick), multi-millisecond VirtualBox/host descheduling stalls of `38–46 ms` still produced `78–148` misses per 500 samples (`22.3%` idle, `22.4%` loaded) with consecutive miss streaks of `8–9`.
3. **No systematic deadline-miss increase from 1,000 dummy iterations:**
   - Because `~2.3 µs` of dummy work is 3–4 orders of magnitude smaller than millisecond-scale VM wake-up stalls, total misses did not systematically rise between `work=0` and `work=1000` (1 ms: `47.3%` vs `45.0%`; 2 ms: `43.5%` vs `31.7%`; 5 ms: `22.3%` vs `22.4%`). Without separating `wake - release` from `finish - wake`, an engineer looking only at miss counts could easily misdiagnose hypervisor/wake-up stalls as control-loop compute overruns.

## 3. Condition Summary (3 Counterbalanced Replicates × 500 Samples = 1,500 Samples Each)

| Period | Work iters | Total misses (/1,500) | Miss rate | Late >= period / Work expired | Rep p50 start lateness (ns, 3 reps) | Rep p99 start lateness (ns, 3 reps) | Max start lateness (ns) | Rep p50 work wall (ns, 3 reps) | Rep p99 work wall (ns, 3 reps) | Max work wall (ns) |
| --- | ---: | ---: | ---: | ---: | --- | --- | ---: | --- | --- | ---: |
| 1,000 µs (1 ms) | 0 | 710 | 47.3% | 710 / 0 | 707,589 / 1,096,519 / 1,212,266 | 2,555,245 / 28,428,429 / 26,249,038 | 31,239,474 | 220 / 70 / 41 | 570 / 901 / 801 | 509,474 |
| 1,000 µs (1 ms) | 1,000 | 675 | 45.0% | 673 / 2 | 928,480 / 1,015,210 / 878,807 | 37,977,843 / 22,248,939 / 7,390,569 | 42,960,126 | 2,243 / 2,233 / 2,263 | 3,084 / 2,854 / 3,055 | 391,107 |
| 2,000 µs (2 ms) | 0 | 652 | 43.5% | 652 / 0 | 1,703,979 / 1,469,979 / 2,868,300 | 44,132,330 / 45,422,344 / 34,380,764 | 51,697,192 | 230 / 230 / 40 | 671 / 1,132 / 961 | 607,737 |
| 2,000 µs (2 ms) | 1,000 | 476 | 31.7% | 476 / 0 | 1,894,027 / 1,546,684 / 1,143,396 | 41,040,078 / 43,075,899 / 27,134,543 | 49,938,844 | 2,224 / 2,253 / 2,354 | 3,536 / 3,335 / 3,306 | 1,555,384 |
| 5,000 µs (5 ms) | 0 | 334 | 22.3% | 334 / 0 | 1,231,687 / 1,505,577 / 1,823,040 | 32,489,578 / 33,566,176 / 38,236,892 | 46,339,572 | 411 / 241 / 380 | 1,372 / 1,142 / 1,282 | 437,251 |
| 5,000 µs (5 ms) | 1,000 | 336 | 22.4% | 336 / 0 | 1,646,603 / 1,736,881 / 1,626,625 | 37,466,075 / 30,298,011 / 35,264,324 | 44,179,296 | 2,394 / 2,534 / 2,454 | 517,787 / 4,016 / 4,077 | 621,579 |

## 4. Per-Run Breakdown (Execution Order)

| # | Tag | Period (µs) | Work | Misses (/500) | Max streak | p50 late (ns) | p99 late (ns) | p50 work (ns) | p99 work (ns) | Worst overrun (ns) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | `RUN_1_1000_0` | 1,000 | 0 | 132 | 3 | 707,589 | 2,555,245 | 220 | 570 | 2,833,460 |
| 2 | `RUN_1_2000_1000` | 2,000 | 1,000 | 231 | 23 | 1,894,027 | 41,040,078 | 2,224 | 3,536 | 43,471,393 |
| 3 | `RUN_1_5000_0` | 5,000 | 0 | 108 | 9 | 1,231,687 | 32,489,578 | 411 | 1,372 | 41,237,817 |
| 4 | `RUN_1_1000_1000` | 1,000 | 1,000 | 225 | 43 | 928,480 | 37,977,843 | 2,243 | 3,084 | 41,962,810 |
| 5 | `RUN_1_2000_0` | 2,000 | 0 | 190 | 24 | 1,703,979 | 44,132,330 | 230 | 671 | 47,349,638 |
| 6 | `RUN_1_5000_1000` | 5,000 | 1,000 | 147 | 8 | 1,646,603 | 37,466,075 | 2,394 | 517,787 | 39,182,000 |
| 7 | `RUN_2_2000_0` | 2,000 | 0 | 162 | 25 | 1,469,979 | 45,422,344 | 230 | 1,132 | 49,697,783 |
| 8 | `RUN_2_5000_1000` | 5,000 | 1,000 | 91 | 8 | 1,736,881 | 30,298,011 | 2,534 | 4,016 | 37,986,118 |
| 9 | `RUN_2_1000_0` | 1,000 | 0 | 276 | 31 | 1,096,519 | 28,428,429 | 70 | 901 | 29,609,859 |
| 10 | `RUN_2_2000_1000` | 2,000 | 1,000 | 197 | 25 | 1,546,684 | 43,075,899 | 2,253 | 3,335 | 47,941,539 |
| 11 | `RUN_2_5000_0` | 5,000 | 0 | 78 | 9 | 1,505,577 | 33,566,176 | 241 | 1,142 | 41,340,354 |
| 12 | `RUN_2_1000_1000` | 1,000 | 1,000 | 257 | 16 | 1,015,210 | 22,248,939 | 2,233 | 2,854 | 26,231,051 |
| 13 | `RUN_3_5000_0` | 5,000 | 0 | 148 | 8 | 1,823,040 | 38,236,892 | 380 | 1,282 | 38,231,594 |
| 14 | `RUN_3_1000_1000` | 1,000 | 1,000 | 193 | 9 | 878,807 | 7,390,569 | 2,263 | 3,055 | 8,879,259 |
| 15 | `RUN_3_2000_0` | 2,000 | 0 | 300 | 21 | 2,868,300 | 34,380,764 | 40 | 961 | 40,374,194 |
| 16 | `RUN_3_5000_1000` | 5,000 | 1,000 | 98 | 8 | 1,626,625 | 35,264,324 | 2,454 | 4,077 | 38,417,687 |
| 17 | `RUN_3_1000_0` | 1,000 | 0 | 302 | 31 | 1,212,266 | 26,249,038 | 41 | 801 | 30,240,115 |
| 18 | `RUN_3_2000_1000` | 2,000 | 1,000 | 48 | 18 | 1,143,396 | 27,134,543 | 2,354 | 3,306 | 34,960,428 |

## 5. Limitations & Honest Interpretation

- **VM vs. Hardware:** VirtualBox on a non-RT Windows host introduces tens of milliseconds of vCPU descheduling jitter. This is expected in a hosted VM and explains why start lateness dominates even at 5 ms periods; it does **not** represent native QNX OS 8 bare-metal RTOS latency on a physical robot controller or Raspberry Pi / x86-64 target.
- **No Phase Reset After Miss:** As documented in `README.md`, `looplens_probe` uses absolute `clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, ...)` without resetting phase after a miss. When a ~40 ms VM stall expires multiple scheduled deadlines, subsequent iterations return immediately and record consecutive misses until caught up.
- **Declared Metadata Only:** The analyzer labels all captures `declared-qnx8-unverified` because CSV metadata is self-declared by the probe binary rather than cryptographically attested by a hardware root of trust.
- **Redistribution & Privacy:** Raw VirtualBox disk images (`vm-qnx8-vbox-sweep/output/disk-vbox*`), QNX SDK files, and auto-generated VM keys (`local/misc_files/*`) remain strictly local and are never copied to `QNX-LoopLens-public-staging`.
