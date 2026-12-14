"""Night shift pipeline: stream the KPI feed, clean it, and total it."""
import argparse
import csv
import json
import pickle
import multiprocessing as mp
import time
import zlib
from datetime import datetime, timezone
from pathlib import Path

from cell import INTERVALS, Cell
from incidents import find_incidents
from sleeping import find_sleeping

# Rules and settings kept in one place so they are easy to change
FEED_START = datetime(2026, 12, 7, tzinfo=timezone.utc)
MIN_DOWN = 2                     # R5 before the change request
MAX_LATE = 24                    # R2: 2 hours = 24 slots
PRB_SCALE = {"CHARLIE": 100}     # CHARLIE sends a 0-1 ratio (the dictionary says BRAVO)
BATCH = 2000


def slot(ts):
    """Turn a timestamp into a slot number from 0 to 575."""
    when = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    return int((when - FEED_START).total_seconds() // 300)


def load_cells(folder):
    with open(folder / "cells.csv", newline="") as f:
        return {row["cell_id"]: row for row in csv.DictReader(f)}


def new_cell(info):
    return Cell(PRB_SCALE.get(info["vendor"], 1))


def worker(folder, inbox, outbox):
    info = load_cells(folder)
    cells = {}
    while (message := inbox.get()) is not None:
        rows, newest = message
        for i, row in rows:
            cell_id = row[2]
            if cell_id not in cells:
                cells[cell_id] = new_cell(info[cell_id])
            cells[cell_id].add(i, row)
        for cell in cells.values():
            cell.finalise(newest - MAX_LATE)
    for cell in cells.values():
        cell.finalise(INTERVALS)
    outbox.put(cells)


def mark_decommissioned(cells, folder):
    """Show silence after a cell was switched off as X, not as missing rows."""
    for name, info in load_cells(folder).items():
        if info["decommissioned_at"] and name in cells:
            status = cells[name].status
            for i in range(max(0, slot(info["decommissioned_at"])), INTERVALS):
                if status[i] == "M":
                    status[i] = "X"


def run(folder, workers):
    """Read the feed line by line and share the cells between the workers."""
    outbox = mp.Queue()
    inboxes = [mp.Queue(maxsize=4) for _ in range(workers)]   # small queue keeps memory low
    processes = [mp.Process(target=worker, args=(folder, q, outbox)) for q in inboxes]
    for p in processes:
        p.start()

    batches = [[] for _ in range(workers)]
    slots = {}
    newest = 0
    count = 0
    with open(folder / "kpi_5min.csv", newline="") as f:
        reader = csv.reader(f)
        next(reader)                                          # header
        for row in reader:
            ts = row[1]
            if ts not in slots:
                slots[ts] = slot(ts)
            i = slots[ts]
            newest = max(newest, i)
            w = zlib.crc32(row[2].encode()) % workers         # same cell, same worker
            batches[w].append((i, row))
            count += 1
            if count % BATCH == 0:
                for q, batch in zip(inboxes, batches):
                    q.put((batch, newest))
                batches = [[] for _ in range(workers)]
    for q, batch in zip(inboxes, batches):
        q.put((batch, newest))
        q.put(None)

    cells = {}
    for _ in processes:
        cells.update(outbox.get())
    for p in processes:
        p.join()
    return cells, count


def report(cells, folder, min_down):
    """Apply the rules to the clean readings, write results.json and print the answers."""
    for cell in cells.values():
        cell.compute()

    clean = sum(len(c.clean) for c in cells.values())
    total_gb = sum(c.bytes for c in cells.values()) / 1_000_000_000
    mean_prb = sum(c.prb_sum for c in cells.values()) / sum(c.prb_count for c in cells.values())

    incidents = find_incidents(cells, folder, FEED_START, min_down)
    unplanned = sum(x["type"] == "unplanned" for x in incidents)
    suspects = find_sleeping(cells, FEED_START)
    mark_decommissioned(cells, folder)

    results = {
        "summary": {"clean_readings": clean, "total_gb": round(total_gb, 2),
                    "unplanned": unplanned, "mean_prb": round(mean_prb, 2)},
        "incidents": incidents,
        "grid": {name: "".join(c.status) for name, c in sorted(cells.items())},
        "suspects": suspects,
    }
    Path("results.json").write_text(json.dumps(results))

    print(f"Clean readings : {clean}")
    print(f"Total GB       : {total_gb:.2f}")
    print(f"Unplanned      : {unplanned} ({len(incidents) - unplanned} planned)")
    print(f"Mean PRB %     : {mean_prb:.2f}")
    print(f"Sleeping       : {','.join(x['cell_id'] for x in suspects)}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="../data", help="folder with the CSV files")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()

    started = time.perf_counter()
    cells, rows = run(Path(args.data), args.workers)
    seconds = time.perf_counter() - started

    # save the clean readings, so late rows can be applied without reading the feed again
    with open("state.pkl", "wb") as f:
        pickle.dump(cells, f)

    print(f"Rows read      : {rows}")
    print(f"Workers {args.workers}: {seconds:.2f}s, {rows / seconds:,.0f} rows/sec")
    report(cells, Path(args.data), MIN_DOWN)


if __name__ == "__main__":
    main()