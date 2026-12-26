import json
from pathlib import Path

import pandas as pd
import streamlit as st


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
BOOTH_PATH = DATA_DIR / "telangana_form20.json"
SUMMARY_PATH = DATA_DIR / "telangana_summary.json"

st.set_page_config(page_title="Telangana Election Intelligence", layout="wide")
st.title("Telangana Election Intelligence")
st.caption("2024 Lok Sabha constituency and CEO Form-20 booth results")

if not BOOTH_PATH.exists() or not SUMMARY_PATH.exists():
    st.warning("Run the backend pipeline to generate the Telangana JSON datasets.")
    st.stop()

with BOOTH_PATH.open(encoding="utf-8") as source:
    booth_document = json.load(source)
with SUMMARY_PATH.open(encoding="utf-8") as source:
    summary = json.load(source)

seats = summary["seats_won"]
cards = st.columns(6)
cards[0].metric("Parliamentary seats", summary["constituency_count"])
for index, party in enumerate(("INC", "BJP", "BRS", "AIMIM"), start=1):
    cards[index].metric(f"{party} seats", seats.get(party, 0))
cards[5].metric("Booths", booth_document["booth_count"])

booths = pd.DataFrame(booth_document["booths"])
if booths.empty:
    st.warning(booth_document["status_message"])
    st.subheader("Constituency summary")
    st.dataframe(pd.DataFrame(summary["constituencies"]), use_container_width=True, hide_index=True)
    st.subheader("Statewide vote share")
    st.bar_chart(pd.Series(summary["statewide_vote_share_percent"]))
    st.stop()

constituencies = sorted(booths["constituency"].dropna().unique())
selected_pc = st.selectbox("Parliamentary constituency", ["All Telangana", *constituencies])
pc_booths = booths if selected_pc == "All Telangana" else booths[booths["constituency"] == selected_pc]
segments = sorted(pc_booths["assembly_segment"].dropna().unique())
selected_segment = st.selectbox("Assembly segment", ["All segments", *segments])
filtered = pc_booths if selected_segment == "All segments" else pc_booths[
    pc_booths["assembly_segment"] == selected_segment
]
search = st.text_input("Search booth ID or polling station")
if search:
    query = search.casefold()
    filtered = filtered[
        filtered["booth_id"].astype(str).str.casefold().str.contains(query)
        | filtered["booth_name"].astype(str).str.casefold().str.contains(query)
    ]

st.subheader("Votes by party")
party_columns = [party for party in ("INC", "BJP", "BRS", "AIMIM", "OTHERS") if party in filtered]
if party_columns:
    st.bar_chart(filtered[party_columns].sum().sort_values(ascending=False))

st.subheader("Booth-level Form-20 results")
st.dataframe(filtered, use_container_width=True, hide_index=True)
st.caption(booth_document.get("location_note", ""))
st.caption("Constituency summary sources and swing calculations are recorded in telangana_summary.json.")
