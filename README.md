# LoopLens for QNX 8

A control-loop timing probe and offline analyzer. It separates wake-up lateness from execution time and reports missed deadlines. The probe runs a dummy workload; it does not drive motors or other actuators.

## Quick start

Python 3.10+; standard library only.

    python looplens.py samples/synthetic.csv
    python report.py samples/synthetic.csv looplens-report.html
    python -B -m unittest discover -s tests -v

The sample is synthetic; it intentionally contains two consecutive misses and a finish exactly on a deadline (not counted as a miss).

## Run the optional QNX probe

The `qnx8-probe` source identifies the bundled probe. Its declared period must be an integer from 1 to 1,000,000 microseconds and its nominal capture must not exceed 120 seconds. Valid declarations are not runtime attestation. The `synthetic` source does not use the probe-specific limits.

You need your own authorized QNX SDP 8 installation and a QNX OS 8 target. From the project's root on the configured host:

    qcc -Vgcc_ntox86_64 -std=c11 -O2 -Wall -Wextra -Werror -o looplens_probe probe/looplens_probe.c

Transfer the matching executable using your target's existing authorized setup. In a QNX shell:

    ./looplens_probe 1000 200 0 > idle.csv
    ./looplens_probe 1000 200 1000 > work.csv

Arguments are period (microseconds), sample count, and dummy work iterations. Transfer CSVs to the host and have LoopLens analyze each separately.

## First virtual-machine measurement

QNX OS 8.0.0 in a VirtualBox x86-64 virtual machine, with a 1 ms loop period: 92/200 deadline misses without extra work and 99/200 with the CPU-only workload. These two short runs are not evidence of a workload effect, a real-robot guarantee, or hardware latency. Scheduler and host jitter affect the results. Raw host records, QNX components, generated VMs, and firmware are not distributed here.

MIT license for the project files only. QNX names and separately supplied software remain subject to their owners' terms.

## 18-run matched VirtualBox sweep

To reproduce the 18-run (9,000-sample) QNX OS 8.0.0 x86-64 VirtualBox sweep verification offline on any host with Python 3.10+:

    python -B verify_sweep.py samples/sweep/looplens-sweep-uart.txt

See [SWEEP-RESULTS.md](SWEEP-RESULTS.md) for the full 18-run breakdown (3,181 / 3,183 misses, or 99.94%, occurred before work started; 1,000 dummy iterations added ~2.0–2.3 µs median work wall time). All captures are labeled declared-qnx8-unverified and reflect this local VM bench only, not physical robot hardware bounds.
