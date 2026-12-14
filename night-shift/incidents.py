"""Turn each cell's down slots into site incidents (rules R5 and R6)."""
import csv
from datetime import datetime, timedelta

IST_OFFSET = timedelta(hours=5, minutes=30)
MIN_DOWN_SLOTS = 2      # R5: 2 or more down slots in a row


def down_runs(status):
    """Return (start, end) for each long enough run of D; end is not included."""
    runs, start = [], None
    for i, state in enumerate(status + ["."]):      # the extra "." closes a last run
        if state == "D" and start is None:
            start = i
        elif state != "D" and start is not None:
            if i - start >= MIN_DOWN_SLOTS:
                runs.append((start, i))
            start = None
    return runs


def load_windows(folder, feed_start):
    """Maintenance windows per site, converted from IST to UTC slot positions."""
    def to_slot(text):
        utc = datetime.strptime(text, "%Y-%m-%d %H:%M") - IST_OFFSET
        return (utc - feed_start.replace(tzinfo=None)).total_seconds() / 300

    windows = {}
    with open(folder / "maintenance.csv", newline="") as f:
        for row in csv.DictReader(f):
            windows.setdefault(row["site_id"], []).append(
                (to_slot(row["start_ist"]), to_slot(row["end_ist"])))
    return windows


def merge(runs):
    """Join runs of one site that overlap in time. runs = [(start, end, cell)]."""
    groups = []
    for start, end, cell in sorted(runs):
        if groups and start < groups[-1]["end"]:    # shares time with the group
            groups[-1]["end"] = max(groups[-1]["end"], end)
            groups[-1]["cells"].add(cell)
        else:
            groups.append({"start": start, "end": end, "cells": {cell}})
    return groups


def find_incidents(cells, folder, feed_start):
    by_site = {}
    for name, cell in cells.items():
        site = name.rsplit("-", 1)[0]
        for start, end in down_runs(cell.status):
            by_site.setdefault(site, []).append((start, end, name))

    def clock(slot):
        return (feed_start + timedelta(minutes=5 * slot)).strftime("%Y-%m-%d %H:%M UTC")

    windows = load_windows(folder, feed_start)
    incidents = []
    for site, runs in by_site.items():
        for group in merge(runs):
            planned = any(a <= group["start"] and group["end"] <= b
                          for a, b in windows.get(site, []))
            incidents.append({
                "site_id": site,
                "cells": sorted(group["cells"]),
                "start": clock(group["start"]),
                "end": clock(group["end"]),
                "duration_min": 5 * (group["end"] - group["start"]),
                "type": "planned" if planned else "unplanned",
            })
    return sorted(incidents, key=lambda x: (x["start"], x["site_id"]))