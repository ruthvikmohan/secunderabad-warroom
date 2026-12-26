"""Build the dashboard dataset from published 2023 Telangana election results."""

from __future__ import annotations

import csv
import io
from pathlib import Path

import requests


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = PROJECT_ROOT / "data" / "telangana_assembly_2023.csv"
SOURCE_COMMIT = "b32dbba9f7693070140f184aad6ecbb14c9f52ed"
SOURCE_BASE_URL = (
    "https://raw.githubusercontent.com/anandology/election-results-2023/"
    f"{SOURCE_COMMIT}/data/S29"
)
CONSTITUENCIES = (70, 71)
SOURCE_REPOSITORY = "https://github.com/anandology/election-results-2023"
OUTPUT_COLUMNS = (
    "election_year",
    "state",
    "ac_no",
    "ac_name",
    "candidate",
    "party",
    "evm_votes",
    "postal_votes",
    "total_votes",
    "percent_votes",
    "is_winner",
    "is_runner_up",
    "source_url",
)


def fetch_constituency_results(ac_no: int) -> tuple[list[dict[str, str]], str]:
    """Fetch a constituency's candidate totals from the pinned data snapshot."""
    url = f"{SOURCE_BASE_URL}/{ac_no:03d}.csv"
    response = requests.get(url, timeout=45)
    response.raise_for_status()

    reader = csv.DictReader(io.StringIO(response.text))
    required_columns = {
        "st_name",
        "ac_no",
        "ac_name",
        "candidate",
        "party",
        "evm_votes",
        "postal_votes",
        "total_votes",
        "percent_votes",
    }
    if not reader.fieldnames or not required_columns.issubset(reader.fieldnames):
        raise ValueError(f"Unexpected election-results columns in {url}")

    rows = list(reader)
    if not rows:
        raise ValueError(f"No candidate results found for constituency {ac_no}")

    for row in rows:
        if int(row["ac_no"]) != ac_no or row["st_name"] != "Telangana":
            raise ValueError(f"Unexpected constituency data in {url}")
        if int(row["evm_votes"]) + int(row["postal_votes"]) != int(row["total_votes"]):
            raise ValueError(f"Inconsistent vote totals in {url}")

    return rows, url


def run(output_path: Path = OUTPUT_PATH) -> Path:
    """Generate the dashboard CSV for Secunderabad AC 70 and AC 71."""
    output_rows: list[dict[str, str]] = []
    for ac_no in CONSTITUENCIES:
        rows, source_url = fetch_constituency_results(ac_no)
        rows.sort(key=lambda row: int(row["total_votes"]), reverse=True)

        for rank, row in enumerate(rows):
            output_rows.append(
                {
                    "election_year": "2023",
                    "state": row["st_name"],
                    "ac_no": row["ac_no"],
                    "ac_name": row["ac_name"],
                    "candidate": row["candidate"],
                    "party": row["party"],
                    "evm_votes": row["evm_votes"],
                    "postal_votes": row["postal_votes"],
                    "total_votes": row["total_votes"],
                    "percent_votes": row["percent_votes"],
                    "is_winner": str(rank == 0).lower(),
                    "is_runner_up": str(rank == 1).lower(),
                    "source_url": source_url,
                }
            )

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        writer.writerows(output_rows)

    print(
        f"Wrote {len(output_rows)} candidate results across "
        f"{len(CONSTITUENCIES)} constituencies to {output_path}"
    )
    return output_path


if __name__ == "__main__":
    run()
