"""Extract booth-level party results from CEO Telangana Form-20 PDFs."""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from difflib import SequenceMatcher
from pathlib import Path
from typing import Mapping, Sequence

import camelot


PARTIES = ("INC", "BJP", "BRS", "AIMIM", "OTHERS")
_ALIASES = {
    "inc": "INC",
    "indian national congress": "INC",
    "bjp": "BJP",
    "bharatiya janata party": "BJP",
    "brs": "BRS",
    "bharat rashtra samithi": "BRS",
    "bharat rastra samithi": "BRS",
    "telangana rashtra samithi": "BRS",
    "trs": "BRS",
    "aimim": "AIMIM",
    "all india majlis e ittehadul muslimeen": "AIMIM",
    "all india majlis ittehadul muslimeen": "AIMIM",
}


def _normalize(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value).casefold()).strip()


def _party_for_header(header: str, candidate_parties: Mapping[str, str]) -> str:
    normalized = _normalize(header)
    for alias, party in _ALIASES.items():
        if alias in normalized:
            return party

    best_name = ""
    best_score = 0.0
    for candidate, party_name in candidate_parties.items():
        candidate_normalized = _normalize(candidate)
        if not candidate_normalized:
            continue
        score = SequenceMatcher(None, candidate_normalized, normalized).ratio()
        if candidate_normalized in normalized or normalized in candidate_normalized:
            score = max(score, 0.92)
        if score > best_score:
            best_name, best_score = party_name, score
    if best_score >= 0.82:
        for alias, party in _ALIASES.items():
            if alias in _normalize(best_name):
                return party
        return "OTHERS"
    return "OTHERS"


def _to_int(value: str) -> int | None:
    digits = re.sub(r"[, ]", "", str(value)).strip()
    if not digits or not re.fullmatch(r"\d+", digits):
        return None
    return int(digits)


def _segment_for_row(
    row: Sequence[str],
    segment_by_number: Mapping[str, str],
    segment_names: Sequence[str],
) -> str | None:
    text = " ".join(str(cell) for cell in row)
    normalized = _normalize(text)

    for segment in sorted(segment_names, key=len, reverse=True):
        if _normalize(segment) and _normalize(segment) in normalized:
            return segment

    match = re.search(
        r"(?:assembly\s*(?:constituency|segment)|ac)\s*(?:no\.?|number)?\s*[:#-]?\s*(\d{1,3})",
        text,
        re.IGNORECASE,
    )
    if match:
        return segment_by_number.get(match.group(1))
    return None


def _column_headers(table_rows: Sequence[Sequence[str]]) -> list[str]:
    width = max((len(row) for row in table_rows), default=0)
    headers: list[str] = []
    for column in range(width):
        values = []
        for row in table_rows[:8]:
            if column < len(row):
                value = str(row[column]).strip()
                if value:
                    values.append(value)
        headers.append(" ".join(values))
    return headers


def parse_form20(
    pdf_path: str | Path,
    *,
    constituency: str,
    assembly_segments: Sequence[Mapping[str, str]],
    candidate_parties: Mapping[str, str],
) -> list[dict[str, object]]:
    """Extract booth rows and fail if the PDF cannot be reliably interpreted."""
    pdf_path = Path(pdf_path)
    if not pdf_path.is_file():
        raise FileNotFoundError(f"Form-20 PDF not found: {pdf_path}")

    tables = camelot.read_pdf(str(pdf_path), flavor="stream", pages="all")
    if not tables:
        ocrmypdf = shutil.which("ocrmypdf")
        if ocrmypdf is None:
            raise RuntimeError(
                f"No text tables found in {pdf_path}; install OCRmyPDF to parse scanned Form-20 PDFs"
            )
        with tempfile.TemporaryDirectory(prefix="form20-ocr-") as temporary_dir:
            searchable_pdf = Path(temporary_dir) / pdf_path.name
            subprocess.run(
                [ocrmypdf, "--skip-text", "--quiet", str(pdf_path), str(searchable_pdf)],
                check=True,
            )
            tables = camelot.read_pdf(str(searchable_pdf), flavor="stream", pages="all")
        if not tables:
            raise ValueError(f"No tabular text found after OCR processing: {pdf_path}")

    segment_by_number = {str(item["ac_no"]): str(item["name"]) for item in assembly_segments}
    segment_names = [str(item["name"]) for item in assembly_segments]
    parsed: list[dict[str, object]] = []

    for table in tables:
        rows = table.df.fillna("").astype(str).values.tolist()
        if not rows:
            continue

        headers = _column_headers(rows)
        party_columns: dict[int, str] = {}
        for column in range(2, len(headers)):
            party_columns[column] = _party_for_header(headers[column], candidate_parties)

        active_segment: str | None = None
        for row in rows:
            segment = _segment_for_row(row, segment_by_number, segment_names)
            numeric_values = [_to_int(cell) for cell in row]
            booth_id = next((value for value in numeric_values[:3] if value is not None), None)

            if booth_id is None:
                if segment:
                    active_segment = segment
                continue
            if not active_segment and segment:
                active_segment = segment

            booth_id_col = next(
                (index for index, value in enumerate(numeric_values[:3]) if value is not None),
                None,
            )
            if booth_id_col is None:
                continue

            booth_name = next(
                (
                    str(cell).strip()
                    for index, cell in enumerate(row)
                    if index != booth_id_col
                    and str(cell).strip()
                    and _to_int(cell) is None
                    and not _segment_for_row([cell], segment_by_number, segment_names)
                ),
                "",
            )
            if not booth_name or not active_segment:
                continue

            party_votes = {party: 0 for party in PARTIES}
            mapped_columns = 0
            for column, party in party_columns.items():
                if column >= len(row):
                    continue
                votes = _to_int(row[column])
                if votes is None:
                    continue
                party_votes[party] += votes
                mapped_columns += 1
            if not mapped_columns:
                continue

            ranked = sorted(
                ((party, votes) for party, votes in party_votes.items() if votes > 0),
                key=lambda item: item[1],
                reverse=True,
            )
            if not ranked:
                continue
            winner = ranked[0][0]
            runner_up = ranked[1][0] if len(ranked) > 1 else None
            winner_votes = ranked[0][1]
            runner_votes = ranked[1][1] if len(ranked) > 1 else 0

            parsed.append(
                {
                    "constituency": constituency,
                    "assembly_segment": active_segment,
                    "booth_id": booth_id,
                    "booth_name": booth_name,
                    **party_votes,
                    "winner": winner,
                    "runner_up": runner_up,
                    "margin": winner_votes - runner_votes,
                    "lat": None,
                    "lon": None,
                    "location_accuracy": "segment-centroid-approximation",
                }
            )

    if not parsed:
        raise ValueError(
            f"Could not extract booth rows with assembly segments from {pdf_path}. "
            "The CEO PDF may be image-only or use an unsupported table layout."
        )
    return parsed
