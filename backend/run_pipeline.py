import os
import sys
from pathlib import Path

import pandas as pd

from enrich import add_locations, add_demographics
from fetch_eci import fetch_form20_pdfs
from parse_form20 import parse_form20


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = PROJECT_ROOT / "data" / "form20_latest.csv"


def run():
    pdfs = fetch_form20_pdfs()
    if not pdfs:
        raise RuntimeError("No Form-20 PDFs were downloaded")

    final = []
    for pdf in pdfs:
        df = parse_form20(pdf)
        df = add_locations(df)
        df = add_demographics(df)
        final.append(df)

    merged = pd.concat(final, ignore_index=True)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    merged.to_csv(OUTPUT_PATH, index=False)
    print(f"Wrote {len(merged)} rows to {OUTPUT_PATH}")


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        print(f"Pipeline failed: {exc}", file=sys.stderr)
        raise
