import sys
from pathlib import Path

import pandas as pd
import streamlit as st


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = PROJECT_ROOT / "data" / "telangana_assembly_2023.csv"

st.set_page_config(page_title="Secunderabad War Room", layout="wide")
st.title("Secunderabad War Room")

if not DATA_PATH.exists():
    st.warning("2023 Telangana election data has not been generated yet.")
    st.stop()

df = pd.read_csv(DATA_PATH)

st.metric("Constituencies", df["ac_no"].nunique())

st.subheader("Votes by party")
st.bar_chart(df.groupby("party")["total_votes"].sum().sort_values(ascending=False))

st.subheader("Candidate results by constituency")
st.dataframe(df, use_container_width=True)

st.caption(
    "Constituency-level totals for AC 70 (Secunderabad) and AC 71 "
    "(Secunderabad Cantt.); these are not booth-level results."
)
