"""Watcher side of the cross-region latency experiment (runs next to PostgreSQL / Flink).

For each trial it polls sales_by_store over one open psql session until the batch is complete and
records t1 (wall clock, UTC epoch ms) right after the query that saw the full batch returned. Start
it BEFORE the sender. PG_HOST/PG_USER/PG_PASSWORD (or the local container) are read from the
environment exactly as in tests/benchmark/measure_latency.py; they are never written to the output.

  python tests/benchmark/region_latency/watcher.py --prefix rlA1 --scenario A --rep 1
"""

from __future__ import annotations

import argparse
import csv
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE.parent))

from measure_latency import Session  # noqa: E402

FIELDS = ["scenario", "rep", "trial", "run_id", "events", "t1_epoch_ms", "poll_round_trip_median_ms", "status"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--scenario", required=True, choices=("A", "B", "C"))
    parser.add_argument("--rep", type=int, required=True)
    parser.add_argument("--events", type=int, default=10)
    parser.add_argument("--trials", type=int, default=30)
    parser.add_argument("--poll-interval", type=float, default=0.05, help="seconds between polls")
    parser.add_argument("--timeout", type=float, default=180.0, help="seconds to wait for each trial")
    parser.add_argument("--out", type=Path, default=ROOT / "reports/runtime/region_latency/watcher.csv")
    args = parser.parse_args()
    if args.events < 1 or args.trials < 1 or args.poll_interval <= 0 or args.rep < 1:
        parser.error("events, trials, rep and poll-interval must be positive")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    new_file = not args.out.exists()
    failed = 0
    session = Session()
    try:
        session.count("warmup")  # pay the connection cost before waiting
        with args.out.open("a", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS, lineterminator="\n")
            if new_file:
                writer.writeheader()
            for trial in range(0, args.trials + 1):
                run_id = f"{args.prefix}_{trial:03d}"
                if session.count(run_id):
                    raise RuntimeError(f"{run_id} already has rows; use a new --prefix")
                deadline = time.monotonic() + args.timeout
                polls, t1, ok = [], "", False
                while time.monotonic() < deadline:
                    before = time.perf_counter()
                    found = session.count(run_id)
                    polls.append((time.perf_counter() - before) * 1000)
                    if found >= args.events:
                        t1, ok = round(time.time_ns() / 1e6, 3), True
                        break
                    time.sleep(args.poll_interval)
                failed += not ok
                writer.writerow({"scenario": args.scenario, "rep": args.rep, "trial": trial, "run_id": run_id,
                                 "events": args.events, "t1_epoch_ms": t1,
                                 "poll_round_trip_median_ms": round(statistics.median(polls), 2) if polls else "",
                                 "status": "PASS" if ok else "FAIL"})
                handle.flush()
                print(f"trial {trial:02d} {run_id}: {'PASS' if ok else 'FAIL'}", flush=True)
    finally:
        session.close()
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
