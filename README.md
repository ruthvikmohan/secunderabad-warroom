# Telangana Election Intelligence

Static GitHub Pages dashboard for the 2024 Telangana Lok Sabha election. It combines CEO Telangana Form-20 booth results with constituency totals and turnout, and compares party vote shares with the 2019 election.

## Data pipeline

Run `python backend/run_pipeline.py` to generate:

- `data/telangana_form20.json` — booth results from the 17 official CEO Telangana Form-20 PDFs.
- `data/telangana_summary.json` — constituency outcomes, party vote shares, turnout, and 2019 swing.

The pipeline uses OCRmyPDF as a fallback for scanned PDFs. Install it alongside the Python dependencies (`pip install -r requirements.txt`) before running locally. Assembly-segment map points are approximate representative locations; Form-20 does not provide polling-station coordinates.

The daily GitHub Actions workflow refreshes and commits the generated data, then deploys the static dashboard. A separate Pages workflow deploys on repository pushes once the JSON data files exist.