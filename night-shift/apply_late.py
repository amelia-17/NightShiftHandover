"""Change request: add the late rows to the saved state, with the new incident rule."""
import argparse
import csv
import pickle
from pathlib import Path

from pipeline import load_cells, new_cell, report, slot

NEW_MIN_DOWN = 3      # an incident now needs 3 down slots in a row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="../data", help="folder with the CSV files")
    folder = Path(parser.parse_args().data)

    with open("state.pkl", "rb") as f:          # written by pipeline.py
        cells = pickle.load(f)
    info = load_cells(folder)

    rows = 0
    changed = set()
    with open(folder / "kpi_late.csv", newline="") as f:
        reader = csv.reader(f)
        next(reader)                            # header
        for row in reader:
            cell_id = row[2]
            if cell_id not in cells:
                cells[cell_id] = new_cell(info[cell_id])
            cells[cell_id].store(slot(row[1]), row)     # R1 still applies
            changed.add(cell_id)
            rows += 1

    print(f"Late rows      : {rows} for {len(changed)} cells")
    report(cells, folder, NEW_MIN_DOWN)


if __name__ == "__main__":
    main()
