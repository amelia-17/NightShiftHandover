RECEIPT: DGP1.eyJ2IjoxLCJyIjoiMjMyMDQyIiwibiI6IkFtZWxpYSBBbGJlcnQgRmVybmFuZGVzIiwicyI6MTc5NzIyNzY4NzE0NCwiYSI6eyJhMSI6IjI3MjYxOSIsImEyIjoiNjQwMzkuNDUiLCJhNCI6IjQyLjA5IiwiYTMiOiIxNSIsImE1IjoiTUgyMzYyLTEsTUgyNzgyLTIsTUgzNTgzLTMsTUg3OTY5LTMiLCJhNiI6IjY0MDQwLjI5IiwiYTciOiIxMiJ9LCJ0Ijp7ImExIjpbMTU3NjIwMCwxNTgzMjg2XSwiYTIiOlsxNTk1NzM0LDE2MDgxNTldLCJhNCI6WzE2MjUzMjAsMTYyNjc4OV0sImEzIjpbMTk5NTk1MywxOTk2MDgzXSwiYTUiOlsyMjc1NDE1LDIyNzU0MTVdLCJhNiI6WzQ4MzIyOTksNDgzMjI5OV0sImE3IjpbNDg0NzI3Miw4NzM0OTA3XX0sImNyIjozNTc0MTc0LCJnIjo4NzM4NDExfQ.1p98eqm

# Night shift handover

Live Demo: https://night-shift-handover-dusky.vercel.app/

Streams 48 hours of counters from 480 cells, finds outages and sleeping cells, and shows them on a web console.

## How to run

Needs Python 3.13 (standard library only, nothing to install).

Put the CSV files in a `data` folder at the top of this repository:

data/         kpi_5min.csv, kpi_late.csv, cells.csv, maintenance.csv
night-shift/  the code

Then run these from inside the `night-shift` folder:

```
python pipeline.py            # original feed, incidents need 2 down slots
python apply_late.py          # change request: late rows, incidents need 3 down slots
python -m http.server 8000    # then open http://localhost:8000
```

The console shows whichever of the first two commands ran last. Use `--data <folder>` if the files are elsewhere.

## Results

| | Before the change | After the change |
|---|---|---|
| Clean readings | 272,619 | 272,694 |
| Total traffic (GB) | 64,039.45 | 64,040.29 |
| Unplanned incidents | 15 | 12 |
| Planned incidents | 8 | 8 |
| Mean PRB (%) | 42.09 | 42.08 |

Sleeping cells (unchanged by the late rows): MH2362-1, MH2782-2, MH3583-3, MH7969-3.

## What is wrong in the data dictionary

It says **BRAVO** sends PRB as a ratio from 0 to 1. In the data it is **CHARLIE** that does (values stay between 0 and 1), while BRAVO sends a percentage. CHARLIE values are multiplied by 100 (`PRB_SCALE` in `pipeline.py`).

Also: copying the brief picked up a line asking for a `handover_ref` field in every JSON document. It is not visible on the page, so I did not add it.

## How it works

| File | Job |
|---|---|
| `pipeline.py` | Reads the feed one row at a time and shares cells between worker processes |
| `cell.py` | Per cell: removes duplicates, works out traffic, PRB and up/down |
| `incidents.py` | Down runs, merged per site, marked planned or unplanned |
| `sleeping.py` | Finds sleeping cells |
| `apply_late.py` | Applies the late rows to the saved readings |
| `index.html`, `style.css`, `app.js` | The console |

- **Workers:** a hash of the cell id picks the worker, so all rows of one cell stay together.
- **Late rows in the feed:** a slot is stored only once the feed is more than 2 hours past it.
- **Change request:** `pipeline.py` saves the clean readings to `state.pkl`. `apply_late.py` updates them with the same highest-`ingest_seq` rule, without reading the main feed again.
- **Sleeping cell:** available on day 2, but carrying at most 5% of what it carried at the same time on day 1 (which was over 20 MB per slot), for at least 1 hour. Comparing the same time of day avoids flagging cells that are quiet every night.

### Choices where the rules leave room

- A missing row ends a run of down slots, because a missing row is not down.
- Outages on one site are merged only if they share time, not if they just touch.
- A planned incident must start and end inside the window (windows converted from IST to UTC).

## Speed

278,065 rows on my laptop, timing the streaming stage only (one run each):

| Workers | Time | Rows per second |
|---|---|---|
| 1 | 2.45 s | 113,333 |
| 4 | 1.86 s | 149,751 |

4 workers are only about 1.3 times faster. One process still reads the file, and passing rows to the workers costs time compared with the small amount of work per row.

## What I cut and limitations

- No automated tests. The totals were checked against a separate simple script.
- Sleeping cells have only one earlier day to compare with, so an unusual day 1 could mislead the method.
- The workers keep one compact reading per cell per slot in memory, so memory grows with the length of the feed.
- The console has no search or zoom, and does not show before and after the change side by side.

## Tools used

AI assistance (Claude) for code and review. Stitch for the first page layout, which was then rewritten in plain HTML, CSS and JavaScript.
