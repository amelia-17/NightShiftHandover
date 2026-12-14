"""Night shift pipeline: stream the KPI feed, clean it, and total it."""
import argparse
import csv
import json
import multiprocessing as mp
import time
import zlib
from datetime import datetime, timezone
from pathlib import Path

from incidents import find_incidents
from sleeping import find_sleeping

# Rules and settings kept in one place so they are easy to change
FEED_START = datetime(2026, 12, 7, tzinfo=timezone.utc)
INTERVALS = 576                  # 48 hours of 5-minute slots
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


class Cell:
    def __init__(self, vendor):
        self.scale = PRB_SCALE.get(vendor, 1)
        self.pending = {}                    # slot -> newest copy of that reading
        self.prev_counter = None
        self.readings = 0
        self.bytes = 0
        self.prb_sum = 0.0
        self.prb_count = 0
        self.status = ["M"] * INTERVALS      # M missing, . up, D down
        self.traffic = [None] * INTERVALS    # bytes carried in each slot

    def add(self, i, row):
        # R1: the highest ingest_seq wins
        old = self.pending.get(i)
        if old is None or int(row[0]) > int(old[0]):
            self.pending[i] = row

    def finalise(self, before):
        """Process, in time order, every slot that can no longer change."""
        for i in sorted(s for s in self.pending if s < before):
            _, _, _, counter, prb, _, _, _, avail = self.pending.pop(i)
            counter = int(counter)
            # R3: running counter; a lower value means the cell restarted
            if self.prev_counter is None:
                volume = 0
            elif counter < self.prev_counter:
                volume = counter
            else:
                volume = counter - self.prev_counter
            self.prev_counter = counter
            self.readings += 1
            self.bytes += volume
            self.traffic[i] = volume
            self.status[i] = "D" if int(avail) == 0 else "."   # R4
            if prb != "":                                      # R7
                self.prb_sum += float(prb) * self.scale
                self.prb_count += 1


def worker(folder, inbox, outbox):
    info = load_cells(folder)
    cells = {}
    while (message := inbox.get()) is not None:
        rows, newest = message
        for i, row in rows:
            cell_id = row[2]
            if cell_id not in cells:
                cells[cell_id] = Cell(info[cell_id]["vendor"])
            cells[cell_id].add(i, row)
        for cell in cells.values():
            cell.finalise(newest - MAX_LATE)
    for cell in cells.values():
        cell.finalise(INTERVALS)
    outbox.put(cells)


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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="../data", help="folder with the three CSV files")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()

    started = time.perf_counter()
    cells, rows = run(Path(args.data), args.workers)
    seconds = time.perf_counter() - started

    clean = sum(c.readings for c in cells.values())
    total_gb = sum(c.bytes for c in cells.values()) / 1_000_000_000
    mean_prb = sum(c.prb_sum for c in cells.values()) / sum(c.prb_count for c in cells.values())

    incidents = find_incidents(cells, Path(args.data), FEED_START)
    unplanned = sum(x["type"] == "unplanned" for x in incidents)

    suspects = find_sleeping(cells, FEED_START)

    results = {
        "summary": {"clean_readings": clean, "total_gb": round(total_gb, 2),
                    "unplanned": unplanned, "mean_prb": round(mean_prb, 2)},
        "incidents": incidents,
        "grid": {name: "".join(c.status) for name, c in sorted(cells.items())},
        "suspects": suspects,
    }
    Path("results.json").write_text(json.dumps(results))

    print(f"Rows read      : {rows}")
    print(f"A1 clean       : {clean}")
    print(f"A2 total GB    : {total_gb:.2f}")
    print(f"A3 unplanned   : {unplanned} ({len(incidents) - unplanned} planned)")
    print(f"A4 mean PRB %  : {mean_prb:.2f}")
    print(f"A5 sleeping    : {','.join(x['cell_id'] for x in suspects)}")
    print(f"Workers {args.workers}: {seconds:.2f}s, {rows / seconds:,.0f} rows/sec")


if __name__ == "__main__":
    main()