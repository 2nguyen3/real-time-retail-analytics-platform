"""Join sender and watcher results and summarize end-to-end latency per scenario and repetition.

latency_ms = t1 (watcher clock) - t0 (sender clock) - offset_ms. offset_ms is how far the watcher
clock is ahead of the sender clock (0 when both run on one VM). Trial 0 (warm-up) is dropped.

  python tests/benchmark/region_latency/summarize.py --sender sender.csv --watcher watcher.csv \
      --offset-ms B=0.4 --offset-ms C=-0.2 --out summary.csv --detail latency-trials.csv
"""

from __future__ import annotations

import argparse
import csv
import statistics
import sys
from pathlib import Path


def percentile(values: list[float], pct: int) -> float:
    ordered = sorted(values)
    return ordered[max(0, (pct * len(ordered) + 99) // 100 - 1)]


def read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sender", type=Path, required=True)
    parser.add_argument("--watcher", type=Path, required=True)
    parser.add_argument("--offset-ms", action="append", default=[], metavar="SCENARIO=MS")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--detail", type=Path)
    args = parser.parse_args()
    offsets = {"A": 0.0, "B": 0.0, "C": 0.0}
    for item in args.offset_ms:
        scenario, _, value = item.partition("=")
        if scenario not in offsets:
            parser.error(f"unknown scenario in --offset-ms: {item}")
        offsets[scenario] = float(value)

    watcher = {row["run_id"]: row for row in read(args.watcher)}
    detail, skipped = [], 0
    for row in read(args.sender):
        peer = watcher.get(row["run_id"])
        if int(row["trial"]) == 0:
            continue
        if not peer or row["status"] != "PASS" or peer["status"] != "PASS":
            skipped += 1
            continue
        detail.append({"scenario": row["scenario"], "rep": int(row["rep"]), "trial": int(row["trial"]),
                       "run_id": row["run_id"], "send_ack_ms": float(row["send_ack_ms"]),
                       "latency_ms": round(float(peer["t1_epoch_ms"]) - float(row["t0_epoch_ms"])
                                           - offsets[row["scenario"]], 1),
                       "poll_rtt_ms": peer["poll_round_trip_median_ms"]})
    if not detail:
        print("no complete trials to summarize", file=sys.stderr)
        return 1
    negative = [d for d in detail if d["latency_ms"] <= 0]
    if negative:
        print(f"WARNING: {len(negative)} non-positive latencies; check the clock offset", file=sys.stderr)

    if args.detail:
        with args.detail.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(detail[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(detail)
    summary = []
    keys = sorted({(d["scenario"], d["rep"]) for d in detail}) + [(s, "all") for s in sorted({d["scenario"] for d in detail})]
    for scenario, rep in keys:
        rows = [d for d in detail if d["scenario"] == scenario and (rep == "all" or d["rep"] == rep)]
        lat = [d["latency_ms"] for d in rows]
        ack = [d["send_ack_ms"] for d in rows]
        summary.append({"scenario": scenario, "rep": rep, "trials": len(rows),
                        "latency_p50_ms": round(statistics.median(lat), 1), "latency_p95_ms": round(percentile(lat, 95), 1),
                        "latency_min_ms": min(lat), "latency_max_ms": max(lat),
                        "send_ack_p50_ms": round(statistics.median(ack), 1),
                        "offset_ms_applied": offsets[scenario]})
    with args.out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(summary[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(summary)
    for row in summary:
        print(row)
    print(f"incomplete or failed trials skipped: {skipped}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
