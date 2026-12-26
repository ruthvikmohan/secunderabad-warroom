import sys
from pathlib import Path

import pandas as pd
import streamlit as st


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = PROJECT_ROOT / "data" / "form20_latest.csv"

st.set_page_config(page_title="Secunderabad War Room", layout="wide")
st.title("Secunderabad War Room")

if not DATA_PATH.exists():
    st.warning("Form-20 data has not been generated yet.")
    st.stop()

df = pd.read_csv(DATA_PATH)

st.metric("Booths", len(df))

party_columns = [column for column in ("INC", "BJP", "BRS", "OTHERS") if column in df.columns]
if party_columns:
    st.subheader("Party vote totals")
    st.bar_chart(df[party_columns].sum())

st.subheader("Booth results")
st.dataframe(df, use_container_width=True)
