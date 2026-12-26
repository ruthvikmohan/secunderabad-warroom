"""Download Secunderabad and Cantonment Form-20 PDFs from the ECI website."""

from __future__ import annotations

import os
import re
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

import requests


ECI_BASE = "https://eci.gov.in/files/category/155-telangana/"
PDF_DIR = Path(__file__).resolve().parents[1] / "data" / "pdfs"
PDF_LINK_PATTERN = re.compile(r"""href=["']([^"']+\.pdf(?:\?[^"']*)?)["']""", re.IGNORECASE)
USER_AGENT = "Mozilla/5.0 (compatible; SecunderabadWarroom/1.0)"
TIMEOUT = 45


def fetch_form20_pdfs(output_dir: Path | None = None) -> list[Path]:
    """Download linked Secunderabad/Cantonment PDFs and return their paths."""
    destination = Path(output_dir) if output_dir is not None else PDF_DIR
    os.makedirs(destination, exist_ok=True)

    response = requests.get(
        ECI_BASE,
        headers={"User-Agent": USER_AGENT},
        timeout=TIMEOUT,
    )
    response.raise_for_status()

    pdf_links = PDF_LINK_PATTERN.findall(response.text)
    target_pdfs = [
        urljoin(ECI_BASE, link)
        for link in pdf_links
        if "secunderabad" in link.casefold() or "cantonment" in link.casefold()
    ]

    downloaded: list[Path] = []
    for url in dict.fromkeys(target_pdfs):
        filename = Path(unquote(urlparse(url).path)).name
        if not filename:
            raise ValueError(f"Could not determine a filename for {url}")
        path = destination / filename

        pdf_response = requests.get(
            url,
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT,
        )
        pdf_response.raise_for_status()
        if not pdf_response.content.startswith(b"%PDF-"):
            raise ValueError(f"ECI returned a non-PDF response for {url}")

        path.write_bytes(pdf_response.content)
        downloaded.append(path)

    return downloaded
