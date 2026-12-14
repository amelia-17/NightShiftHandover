"""Find sleeping cells: available on day 2 but carrying nothing when normally busy."""
from datetime import timedelta

DAY = 288                 # 5-minute slots in a day
BUSY_BYTES = 20_000_000   # "normally busy": over 20 MB in the same slot on day 1
QUIET_SHARE = 0.05        # "nothing": at most 5% of that day-1 traffic
MIN_SLOTS = 12            # it must last at least 1 hour


def longest_quiet_run(cell):
    """Return the day-2 slots of the longest stretch with traffic missing."""
    best, run = [], []
    for i in range(DAY, 2 * DAY):
        today, yesterday = cell.traffic[i], cell.traffic[i - DAY]
        if cell.status[i] == "D":            # down is an outage, not sleeping
            run = []
        if cell.status[i] != "." or yesterday is None:
            continue                         # missing data neither adds nor breaks
        if yesterday > BUSY_BYTES and today <= QUIET_SHARE * yesterday:
            run.append(i)
        else:
            run = []
        if len(run) > len(best):
            best = list(run)
    return best


def to_mb(values):
    """Bytes to MB for the charts; None stays None (missing row)."""
    return [None if v is None else round(v / 1e6, 1) for v in values]


def find_sleeping(cells, feed_start):
    def clock(slot):
        return (feed_start + timedelta(minutes=5 * slot)).strftime("%Y-%m-%d %H:%M UTC")

    suspects = []
    for name, cell in sorted(cells.items()):
        run = longest_quiet_run(cell)
        if len(run) < MIN_SLOTS:
            continue
        first, last = run[0], run[-1]
        today = sum(cell.traffic[i] for i in run) / len(run)
        yesterday = sum(cell.traffic[i - DAY] for i in run) / len(run)
        for i in run:
            cell.status[i] = "S"             # shown on the console map
        suspects.append({
            "cell_id": name,
            "start": clock(first),
            "end": clock(last + 1),
            "reason": (f"Available, but averaged {today / 1e6:.1f} MB per 5 min; "
                       f"same time on day 1: {yesterday / 1e6:.1f} MB"),
            "day1": to_mb(cell.traffic[:DAY]),
            "day2": to_mb(cell.traffic[DAY:]),
        })
    return suspects