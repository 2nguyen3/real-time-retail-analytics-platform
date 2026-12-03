"""Sender side of the cross-region latency experiment (runs next to Kafka).

Each trial sends a small batch under its own run_id and records t0 (wall clock, UTC epoch ms) just
before the first message is handed to the Producer. Trial 0 is a warm-up and is dropped by
summarize.py. The watcher (watcher.py) records when the rows become visible in PostgreSQL.

  python tests/benchmark/region_latency/sender.py --input ~/bench_sor/sor10_c01.jsonl \
      --prefix rlA1 --scenario A --rep 1
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from producer.kafka_common import Publisher, check_run_id, settings  # noqa: E402
from producer.replay import read_records  # noqa: E402

FIELDS = ["scenario", "rep", "trial", "run_id", "events", "t0_epoch_ms", "send_ack_ms", "status"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="JSONL transaction file")
    parser.add_argument("--prefix", required=True, help="run_id prefix, unique per repetition")
    parser.add_argument("--scenario", required=True, choices=("A", "B", "C"))
    parser.add_argument("--rep", type=int, required=True)
    parser.add_argument("--events", type=int, default=10, help="messages per trial")
    parser.add_argument("--trials", type=int, default=30, help="measured trials (plus one warm-up)")
    parser.add_argument("--pause", type=float, default=5.0, help="seconds between trials")
    parser.add_argument("--bootstrap-servers")
    parser.add_argument("--topic")
    parser.add_argument("--out", type=Path, default=ROOT / "reports/runtime/region_latency/sender.csv")
    args = parser.parse_args()
    if args.events < 1 or args.trials < 1 or args.pause < 0 or args.rep < 1:
        parser.error("events, trials and rep must be positive; pause must not be negative")
    check_run_id(f"{args.prefix}_000")
    records = list(read_records(args.input, args.events))
    if len(records) < args.events:
        parser.error("--input has fewer lines than --events")
    bootstrap, topic = settings(args.bootstrap_servers, args.topic)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    new_file = not args.out.exists()
    failed = 0
    with args.out.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, lineterminator="\n")
        if new_file:
            writer.writeheader()
        for trial in range(0, args.trials + 1):
            run_id = f"{args.prefix}_{trial:03d}"
            publisher = Publisher(bootstrap, topic, run_id)
            publisher.client.list_topics(topic, timeout=10)  # connect before the clock starts
            t0 = time.time_ns()
            for record in records:
                publisher.send(record)
            stats = publisher.finish()
            acked = time.time_ns()
            ok = stats["test_status"] == "PASS"
            failed += not ok
            writer.writerow({"scenario": args.scenario, "rep": args.rep, "trial": trial, "run_id": run_id,
                             "events": args.events, "t0_epoch_ms": round(t0 / 1e6, 3),
                             "send_ack_ms": round((acked - t0) / 1e6, 1), "status": "PASS" if ok else "FAIL"})
            handle.flush()
            print(f"trial {trial:02d} {run_id}: {'PASS' if ok else 'FAIL'} ack {(acked - t0) / 1e6:.0f} ms", flush=True)
            if trial < args.trials:
                time.sleep(args.pause)
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
