"""Everything the pipeline remembers about one cell."""

INTERVALS = 576      # 48 hours of 5-minute slots


class Cell:
    def __init__(self, prb_scale):
        self.prb_scale = prb_scale
        self.pending = {}    # slot -> newest raw row that may still be replaced
        self.clean = {}      # slot -> (ingest_seq, counter, prb, is_down)

    def add(self, i, row):
        """Hold a row from the live feed. R1: the highest ingest_seq wins."""
        old = self.pending.get(i)
        if old is None or int(row[0]) > int(old[0]):
            self.pending[i] = row

    def finalise(self, before):
        """Store every slot that can no longer change in the live feed."""
        for i in [s for s in self.pending if s < before]:
            self.store(i, self.pending.pop(i))

    def store(self, i, row):
        """Keep only the values we need. R1 applies here too, for late rows."""
        seq, _, _, counter, prb, _, _, _, avail = row
        if i not in self.clean or int(seq) > self.clean[i][0]:
            prb = float(prb) * self.prb_scale if prb != "" else None   # R7
            self.clean[i] = (int(seq), int(counter), prb, int(avail) == 0)   # R4

    def compute(self):
        """Work out traffic, PRB and up/down from the clean readings, in time order."""
        self.status = ["M"] * INTERVALS      # M missing, . up, D down
        self.traffic = [None] * INTERVALS    # bytes carried in each slot
        self.bytes = 0
        self.prb_sum = 0.0
        self.prb_count = 0
        previous = None
        for i in sorted(self.clean):
            _, counter, prb, is_down = self.clean[i]
            # R3: running counter; a lower value means the cell restarted
            if previous is None:
                volume = 0
            elif counter < previous:
                volume = counter
            else:
                volume = counter - previous
            previous = counter
            self.bytes += volume
            self.traffic[i] = volume
            self.status[i] = "D" if is_down else "."
            if prb is not None:
                self.prb_sum += prb
                self.prb_count += 1