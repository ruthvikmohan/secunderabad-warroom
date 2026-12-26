import os

import camelot
import pandas as pd


_COLUMNS = ["booth_id", "booth_name", "INC", "BJP", "BRS", "OTHERS"]


def parse_form20(pdf_path):
    """Extract the six booth-level columns from an ECI Form-20 PDF."""
    if not os.path.isfile(pdf_path):
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    tables = camelot.read_pdf(str(pdf_path), flavor="stream", pages="all")
    if not tables:
        raise ValueError(f"No tables found in {pdf_path}")

    frames = [table.df for table in tables if not table.df.empty]
    if not frames:
        raise ValueError(f"No data found in {pdf_path}")

    df = pd.concat(frames, ignore_index=True)

    if df.shape[1] < len(_COLUMNS):
        raise ValueError(
            f"Expected at least {len(_COLUMNS)} columns in {pdf_path}, "
            f"found {df.shape[1]}"
        )

    df = df.iloc[:, : len(_COLUMNS)].copy()
    df.columns = _COLUMNS

    # Remove repeated PDF headers and rows that contain no numeric party values.
    df = df[~df["booth_id"].astype(str).str.strip().str.lower().isin(["booth id", "booth_id"])]
    for column in ("INC", "BJP", "BRS", "OTHERS"):
        df[column] = pd.to_numeric(df[column].astype(str).str.replace(",", "", regex=False), errors="coerce")

    df = df.dropna(subset=["INC", "BJP", "BRS"], how="all")

    party_columns = ["INC", "BJP", "BRS"]
    df[party_columns] = df[party_columns].fillna(0)
    df["winner"] = df[party_columns].idxmax(axis=1)
    df["runner_up"] = df[party_columns].apply(
        lambda row: row.drop(labels=row.idxmax()).idxmax(), axis=1
    )
    df["votes_winner"] = df.apply(lambda row: row[row["winner"]], axis=1)
    df["votes_runner"] = df.apply(lambda row: row[row["runner_up"]], axis=1)
    df["margin"] = df["votes_winner"] - df["votes_runner"]

    return df
