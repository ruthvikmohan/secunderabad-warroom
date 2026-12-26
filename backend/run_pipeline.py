"""Build statewide Telangana Lok Sabha booth and constituency JSON datasets."""

from __future__ import annotations

import csv
import io
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable
from urllib.parse import quote

import requests

from fetch_eci import (
    INDEX_URL,
    USER_AGENT,
    Form20Source,
    fetch_form20_pdfs,
    fetch_form20_source_list,
)
from parse_form20 import PARTIES, parse_form20


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
BOOTH_OUTPUT = DATA_DIR / "telangana_form20.json"
SUMMARY_OUTPUT = DATA_DIR / "telangana_summary.json"
MANIFEST_PATH = DATA_DIR / "form20_source_manifest.json"
CENTROIDS_PATH = DATA_DIR / "segment_centroids.json"
TIMEOUT = 90

PC_FILES = {
    1: ("Adilabad", "Telangana_Adilabad_1.csv"),
    2: ("Peddapalle", "Telangana_Peddapalle_2.csv"),
    3: ("Karimnagar", "Telangana_Karimnagar_3.csv"),
    4: ("Nizamabad", "Telangana_Nizamabad_4.csv"),
    5: ("Zahirabad", "Telangana_Zahirabad_5.csv"),
    6: ("Medak", "Telangana_Medak_6.csv"),
    7: ("Malkajgiri", "Telangana_Malkajgiri_7.csv"),
    8: ("Secunderabad", "Telangana_Secunderabad_8.csv"),
    9: ("Hyderabad", "Telangana_Hyderabad_9.csv"),
    10: ("Chevella", "Telangana_Chevella_10.csv"),
    11: ("Mahbubnagar", "Telangana_Mahbubnagar_11.csv"),
    12: ("Nagarkurnool", "Telangana_Nagarkurnool_12.csv"),
    13: ("Nalgonda", "Telangana_Nalgonda_13.csv"),
    14: ("Bhongir", "Telangana_Bhongir_14.csv"),
    15: ("Warangal", "Telangana_Warangal_15.csv"),
    16: ("Mahabubabad", "Telangana_Mahabubabad_16.csv"),
    17: ("Khammam", "Telangana_Khammam_17.csv"),
}

# Pinned public snapshots: candidate results are ECI data; turnouts are IndiaVotes data.
ECI_RESULTS_BASE = (
    "https://raw.githubusercontent.com/muntazir99/General_election_Analysis_2024/"
    "9c0949ee04cc6c760edaf2aec27847db15a5eaa3/data/Telangana"
)
INDIAVOTES_TURNOUT_BASE = (
    "https://raw.githubusercontent.com/ujjwaltyagi2000/manthan/"
    "ddbe5b56bf42e3d99936cfeee90d8473d9d95b9e/data/raw"
)
INDIAVOTES_2019_RESULTS_URL = (
    "https://raw.githubusercontent.com/ujjwaltyagi2000/manthan/"
    "ddbe5b56bf42e3d99936cfeee90d8473d9d95b9e/data/raw/all_turnout_2019.csv"
)
ASSEMBLY_CROSSWALK_URL = (
    "https://raw.githubusercontent.com/everypolitician/proto-commons-india/"
    "aa100aff20f0b6130254b7f95ec62d09dc4bf364/"
    "boundaries/build/telangana-ac/telangana-ac.csv"
)
SOURCE_URLS = {
    "form20_index": INDEX_URL,
    "2024_candidate_results": "https://github.com/muntazir99/General_election_Analysis_2024",
    "indiavotes_turnout": "https://github.com/ujjwaltyagi2000/manthan",
    "2019_party_results": INDIAVOTES_2019_RESULTS_URL,
    "assembly_crosswalk": "https://github.com/everypolitician/proto-commons-india",
    "segment_geocoding": "https://www.openstreetmap.org/",
}


def _get_text(url: str) -> str:
    response = requests.get(
        url,
        headers={"User-Agent": USER_AGENT},
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    return response.text


def _party_key(party: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", " ", party.casefold()).strip()
    if normalized in {"inc", "indian national congress"}:
        return "INC"
    if normalized in {"bjp", "bharatiya janata party", "bharatiya janta party"}:
        return "BJP"
    if normalized in {
        "brs",
        "bharat rashtra samithi",
        "bharat rastra samithi",
        "telangana rashtra samithi",
        "trs",
    }:
        return "BRS"
    if normalized in {
        "aimim",
        "all india majlis e ittehadul muslimeen",
        "all india majlis ittehadul muslimeen",
    }:
        return "AIMIM"
    return "OTHERS"


def _name_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.casefold())


def _pc_key(value: str) -> str:
    key = _name_key(value)
    return {
        "chelvella": "chevella",
        "secundrabad": "secunderabad",
        "bhuvanagiri": "bhongir",
        "nagarkurnool": "nagarkurnool",
    }.get(key, key)


def _read_2024_candidates() -> tuple[dict[str, list[dict[str, str]]], dict[str, dict[str, str]]]:
    by_constituency: dict[str, list[dict[str, str]]] = {}
    candidate_parties: dict[str, dict[str, str]] = {}
    for _, (constituency, filename) in PC_FILES.items():
        url = f"{ECI_RESULTS_BASE}/{quote(filename)}"
        reader = csv.DictReader(io.StringIO(_get_text(url)))
        required = {"Candidate", "Party", "Total Votes", "Constituency Name"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f"Unexpected 2024 candidate-result schema at {url}")

        rows = []
        for row in reader:
            if _name_key(row["Constituency Name"]) != _name_key(constituency):
                raise ValueError(f"Unexpected constituency name in {url}: {row['Constituency Name']}")
            votes = int(row["Total Votes"].replace(",", ""))
            rows.append(
                {
                    "candidate": row["Candidate"].strip(),
                    "party": row["Party"].strip(),
                    "party_group": _party_key(row["Party"]),
                    "votes": str(votes),
                    "vote_share": row["% of Votes"].strip().rstrip("%"),
                }
            )
        if not rows:
            raise ValueError(f"No candidate results found at {url}")
        by_constituency[constituency] = rows
        candidate_parties[constituency] = {
            row["candidate"]: row["party"] for row in rows
        }
    if len(by_constituency) != 17:
        raise ValueError(f"Expected results for 17 parliamentary constituencies, found {len(by_constituency)}")
    return by_constituency, candidate_parties


def _read_india_votes_turnout(year: int) -> dict[str, dict[str, object]]:
    response = _get_text(f"{INDIAVOTES_TURNOUT_BASE}/turnout_data_{year}.csv")
    lines = response.splitlines()
    if len(lines) < 3:
        raise ValueError(f"IndiaVotes turnout dataset for {year} is empty")
    reader = csv.DictReader(lines[1:])
    results: dict[str, dict[str, object]] = {}
    for row in reader:
        state = row.get("State", "").strip()
        if _name_key(state) != "telangana":
            continue
        constituency = row.get("PC Name", "").strip()
        if not constituency:
            continue
        turnout = re.search(r"\d+(?:\.\d+)?", row.get("Turnout", ""))
        results[_pc_key(constituency)] = {
            "constituency": constituency,
            "electors": int(re.sub(r"\D", "", row.get("Electors", "")) or 0),
            "votes_polled": int(re.sub(r"\D", "", row.get("Votes", "")) or 0),
            "turnout_percent": float(turnout.group()) if turnout else None,
        }
    return results


def _read_2019_candidate_results() -> dict[str, list[dict[str, object]]]:
    reader = csv.DictReader(io.StringIO(_get_text(INDIAVOTES_2019_RESULTS_URL)))
    if not reader.fieldnames:
        raise ValueError("IndiaVotes 2019 candidate-results dataset is missing headers")
    fields = {field.strip(): field for field in reader.fieldnames}
    required = {
        "State Name",
        "PC NAME",
        "PARTY NAME",
        "TOTAL",
        "OVER TOTAL VOTES POLLED IN CONSTITUENCY",
    }
    if not required.issubset(fields):
        raise ValueError("Unexpected IndiaVotes 2019 candidate-results schema")

    by_constituency: dict[str, list[dict[str, object]]] = {}
    for row in reader:
        state = _name_key(row[fields["State Name"]])
        if state != "telangana":
            continue
        constituency = row[fields["PC NAME"]].strip()
        key = _pc_key(constituency)
        expected = {_name_key(name): name for name, _ in PC_FILES.values()}
        if key not in expected:
            continue
        by_constituency.setdefault(expected[key], []).append(
            {
                "party": row[fields["PARTY NAME"]].strip(),
                "party_group": _party_key(row[fields["PARTY NAME"]]),
                "votes": int(float(row[fields["TOTAL"]].replace(",", ""))),
                "vote_share": float(
                    row[fields["OVER TOTAL VOTES POLLED IN CONSTITUENCY"]]
                ),
            }
        )

    missing = sorted(set(name for name, _ in PC_FILES.values()) - set(by_constituency))
    if missing:
        raise ValueError(f"2019 party results are missing constituencies: {', '.join(missing)}")
    return by_constituency


def _read_assembly_segments() -> tuple[dict[str, list[dict[str, str]]], dict[str, list[dict[str, str]]]]:
    reader = csv.DictReader(io.StringIO(_get_text(ASSEMBLY_CROSSWALK_URL)))
    required = {"AC_NO", "AC_NAME", "PC_NO", "PC_NAME"}
    if not reader.fieldnames or not required.issubset(reader.fieldnames):
        raise ValueError("Unexpected assembly constituency crosswalk schema")

    by_pc_no: dict[str, list[dict[str, str]]] = {}
    for row in reader:
        pc_no = row["PC_NO"].strip()
        if not pc_no or pc_no == "-":
            continue
        by_pc_no.setdefault(pc_no, []).append(
            {"ac_no": row["AC_NO"].strip(), "name": row["AC_NAME"].strip()}
        )
    ordered = {str(number): list(values) for number, values in by_pc_no.items()}
    by_pc_name = {
        name: ordered.get(str(number), [])
        for number, (name, _) in PC_FILES.items()
    }
    if sum(bool(items) for items in by_pc_name.values()) != 17:
        raise ValueError("Assembly segment crosswalk does not cover all 17 PCs")
    return by_pc_name, ordered


def _load_centroids(segments: Iterable[str]) -> dict[str, dict[str, float]]:
    """Geocode segment-level representative points; cache results between runs."""
    if CENTROIDS_PATH.exists():
        centroids = json.loads(CENTROIDS_PATH.read_text(encoding="utf-8"))
    else:
        centroids = {}

    missing = [name for name in sorted(set(segments)) if name not in centroids]
    for index, name in enumerate(missing):
        try:
            response = requests.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": f"{name}, Telangana, India", "format": "jsonv2", "limit": 1},
                headers={"User-Agent": "SecunderabadWarroom/2.0 (public election data dashboard)"},
                timeout=20,
            )
            response.raise_for_status()
            matches = response.json()
            if matches:
                centroids[name] = {
                    "lat": float(matches[0]["lat"]),
                    "lon": float(matches[0]["lon"]),
                }
        except requests.RequestException as exc:
            print(f"Could not geocode assembly segment {name}: {exc}")
        if index + 1 < len(missing):
            time.sleep(1.1)

    CENTROIDS_PATH.write_text(json.dumps(centroids, indent=2), encoding="utf-8")
    return centroids


def _load_existing_booths(
    source_list: list[Form20Source] | None,
) -> list[dict[str, object]] | None:
    if not BOOTH_OUTPUT.is_file():
        return None
    try:
        if source_list is not None:
            if not MANIFEST_PATH.is_file():
                return None
            manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
            existing_sources = manifest.get("sources", [])
            current_sources = sorted((source.constituency, source.url) for source in source_list)
            stored_sources = sorted(
                (source.get("constituency", ""), source.get("url", ""))
                for source in existing_sources
            )
            if stored_sources != current_sources:
                return None
        data = json.loads(BOOTH_OUTPUT.read_text(encoding="utf-8"))
        booths = data.get("booths", [])
        return booths if booths else None
    except (OSError, ValueError, TypeError):
        return None


def _build_summary(
    candidate_results: dict[str, list[dict[str, str]]],
    previous_results: dict[str, list[dict[str, object]]],
    turnout_2019: dict[str, dict[str, object]],
    turnout_2024: dict[str, dict[str, object]],
) -> dict[str, object]:
    constituencies = []
    statewide_2024 = {party: 0 for party in PARTIES}
    statewide_2019 = {party: 0 for party in PARTIES}
    seats_won = {party: 0 for party in ("INC", "BJP", "BRS", "AIMIM")}

    for pc_no, (name, _) in PC_FILES.items():
        current_rows = candidate_results[name]
        current_totals = {party: 0 for party in PARTIES}
        for row in current_rows:
            current_totals[row["party_group"]] += int(row["votes"])
        current_valid_votes = sum(current_totals.values())

        previous_rows = previous_results[name]
        previous_totals = {party: 0 for party in PARTIES}
        for row in previous_rows:
            previous_totals[row["party_group"]] += int(row["votes"])
        previous_valid_votes = sum(previous_totals.values())

        winner = max(current_rows, key=lambda row: int(row["votes"]))
        winner_party = winner["party_group"]
        if winner_party in seats_won:
            seats_won[winner_party] += 1

        current_turnout = turnout_2024.get(_pc_key(name))
        previous_turnout = turnout_2019.get(_pc_key(name))
        party_shares = {}
        swings = {}
        for party in PARTIES:
            share_2024 = (
                round(current_totals[party] * 100 / current_valid_votes, 3)
                if current_valid_votes
                else None
            )
            share_2019 = (
                round(previous_totals[party] * 100 / previous_valid_votes, 3)
                if previous_valid_votes
                else None
            )
            party_shares[party] = share_2024
            swings[party] = (
                round(share_2024 - share_2019, 3)
                if share_2024 is not None and share_2019 is not None
                else None
            )
            statewide_2024[party] += current_totals[party]
            statewide_2019[party] += previous_totals[party]

        constituencies.append(
            {
                "pc_no": pc_no,
                "constituency": name,
                "winner": winner["candidate"],
                "winner_party": winner_party,
                "winner_party_name": winner["party"],
                "winning_margin": int(winner["votes"])
                - sorted((int(row["votes"]) for row in current_rows), reverse=True)[1],
                "votes_by_party": current_totals,
                "vote_share_percent": party_shares,
                "swing_vs_2019_pp": swings,
                "turnout_percent": (
                    current_turnout["turnout_percent"] if current_turnout else None
                ),
                "electors": current_turnout["electors"] if current_turnout else None,
                "votes_polled": current_turnout["votes_polled"] if current_turnout else None,
                "turnout_2019_percent": (
                    previous_turnout["turnout_percent"] if previous_turnout else None
                ),
            }
        )

    statewide_valid_2024 = sum(statewide_2024.values())
    statewide_valid_2019 = sum(statewide_2019.values())
    statewide_shares_2024 = {
        party: round(votes * 100 / statewide_valid_2024, 3) if statewide_valid_2024 else None
        for party, votes in statewide_2024.items()
    }
    statewide_shares_2019 = {
        party: round(votes * 100 / statewide_valid_2019, 3) if statewide_valid_2019 else None
        for party, votes in statewide_2019.items()
    }
    statewide_swing = {
        party: round(statewide_shares_2024[party] - statewide_shares_2019[party], 3)
        if statewide_shares_2024[party] is not None
        and statewide_shares_2019[party] is not None
        else None
        for party in PARTIES
    }

    return {
        "state": "Telangana",
        "election_year": 2024,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "constituency_count": len(constituencies),
        "seats_won": seats_won,
        "statewide_vote_share_percent": statewide_shares_2024,
        "statewide_vote_share_2019_percent": statewide_shares_2019,
        "statewide_swing_vs_2019_pp": statewide_swing,
        "party_votes": statewide_2024,
        "constituencies": constituencies,
        "sources": {
            **SOURCE_URLS,
            "2024_candidate_results": SOURCE_URLS["2024_candidate_results"],
            "2019_party_results": INDIAVOTES_2019_RESULTS_URL,
            "indiavotes_turnout_2019": f"{INDIAVOTES_TURNOUT_BASE}/turnout_data_2019.csv",
            "indiavotes_turnout_2024": f"{INDIAVOTES_TURNOUT_BASE}/turnout_data_2024.csv",
        },
    }


def run() -> tuple[Path, Path]:
    """Build the two JSON datasets required by GitHub Pages."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    source_error = None
    try:
        sources = fetch_form20_source_list()
    except requests.RequestException as exc:
        sources = None
        source_error = f"CEO Telangana Form-20 index is unavailable: {exc}"
        print(f"WARNING: {source_error}")

    booths = _load_existing_booths(sources)
    candidate_results, candidate_parties = _read_2024_candidates()
    segments_by_pc, segments_by_pc_no = _read_assembly_segments()

    if sources is not None and booths is None:
        downloaded = fetch_form20_pdfs()
        booths = []
        for source, pdf_path in downloaded:
            pc_no = next(
                number for number, (name, _) in PC_FILES.items()
                if _name_key(name) == _name_key(source.constituency)
            )
            booths.extend(
                parse_form20(
                    pdf_path,
                    constituency=source.constituency,
                    assembly_segments=segments_by_pc[str(pc_no)],
                    candidate_parties=candidate_parties[source.constituency],
                )
            )
    elif booths is None:
        booths = []

    centroids = _load_centroids(
        str(row["assembly_segment"]) for row in booths if row.get("assembly_segment")
    )
    for booth in booths:
        location = centroids.get(str(booth["assembly_segment"]))
        if location:
            booth["lat"] = location["lat"]
            booth["lon"] = location["lon"]

    turnout_2019 = _read_india_votes_turnout(2019)
    turnout_2024 = _read_india_votes_turnout(2024)
    previous_results = _read_2019_candidate_results()
    summary = _build_summary(
        candidate_results,
        previous_results,
        turnout_2019,
        turnout_2024,
    )
    segment_to_pc = {}
    for pc_no, segments in segments_by_pc_no.items():
        for segment in segments:
            segment_to_pc[segment["name"]] = pc_no

    booth_data_available = bool(booths)
    status_message = (
        f"{len(booths):,} booth rows loaded from CEO Telangana Form-20 PDFs."
        if sources is not None
        else (
            f"CEO Telangana Form-20 data could not be refreshed. Showing "
            f"{len(booths):,} previously cached booth rows."
            if booth_data_available
            else "Booth-level Form-20 data is temporarily unavailable because the official CEO Telangana source is timing out. Constituency results and turnout are current; booth results have not been fabricated."
        )
    )
    booth_document = {
        "state": "Telangana",
        "election": "Lok Sabha General Election",
        "election_year": 2024,
        "booth_count": len(booths),
        "booth_data_available": booth_data_available,
        "status_message": status_message,
        "location_note": (
            "Form-20 does not contain booth coordinates. Map locations are approximate "
            "OpenStreetMap-geocoded assembly-segment representative points; booths in "
            "the same segment share a point and are not shown at their actual polling places."
        ),
        "sources": SOURCE_URLS,
        "booths": booths,
    }
    BOOTH_OUTPUT.write_text(json.dumps(booth_document, ensure_ascii=False), encoding="utf-8")
    SUMMARY_OUTPUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    if sources is not None:
        MANIFEST_PATH.write_text(
            json.dumps(
                {
                    "sources": [
                        {"constituency": source.constituency, "url": source.url}
                        for source in sources
                    ],
                    "constituency_to_segment_crosswalk_count": len(segment_to_pc),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
    print(
        f"Wrote {len(booths)} Form-20 booth rows across 17 parliamentary "
        f"constituencies to {BOOTH_OUTPUT} and {SUMMARY_OUTPUT}"
    )
    return BOOTH_OUTPUT, SUMMARY_OUTPUT


if __name__ == "__main__":
    run()
