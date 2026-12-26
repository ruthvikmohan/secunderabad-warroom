"""Download the 2024 Telangana Lok Sabha Form-20 PDFs from the CEO index."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

import requests
from html.parser import HTMLParser


INDEX_URL = "https://ceotelangana.nic.in/HOP-2024/INDEX_2024.html"
PDF_DIR = Path(__file__).resolve().parents[1] / "data" / "pdfs" / "lok-sabha-2024"
EXPECTED_CONSTITUENCIES = 17
TIMEOUT = 90
USER_AGENT = "SecunderabadWarroom/2.0 (GitHub Pages public election-data dashboard)"


@dataclass(frozen=True)
class Form20Source:
    constituency: str
    url: str


class _LinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "a":
            self._href = dict(attrs).get("href")
            self._text = []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._href:
            self.links.append((self._href, " ".join(self._text).strip()))
            self._href = None
            self._text = []


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", unquote(value).casefold())


def _constituency_from_link(href: str, label: str) -> str:
    """Resolve an index link to its PC name using visible text or PDF filename."""
    text = _slug(f"{label} {Path(urlparse(href).path).stem}")
    aliases = {
        "Adilabad": ("adilabad",),
        "Peddapalle": ("peddapalle", "peddapalli"),
        "Karimnagar": ("karimnagar",),
        "Nizamabad": ("nizamabad",),
        "Zahirabad": ("zahirabad", "zaheerabad"),
        "Medak": ("medak",),
        "Malkajgiri": ("malkajgiri",),
        "Secunderabad": ("secunderabad", "secundrabad"),
        "Hyderabad": ("hyderabad",),
        "Chevella": ("chevella", "chelvella"),
        "Mahbubnagar": ("mahbubnagar", "mahabubnagar"),
        "Nagarkurnool": ("nagarkurnool",),
        "Nalgonda": ("nalgonda",),
        "Bhongir": ("bhongir", "bhuvanagiri"),
        "Warangal": ("warangal",),
        "Mahabubabad": ("mahabubabad", "mahbubabad"),
        "Khammam": ("khammam",),
    }
    for name, variants in aliases.items():
        if any(variant in text for variant in variants):
            return name
    raise ValueError(f"Cannot identify Telangana parliamentary constituency from link: {href}")


def discover_form20_sources(index_html: str, index_url: str = INDEX_URL) -> list[Form20Source]:
    parser = _LinkParser()
    parser.feed(index_html)

    sources: list[Form20Source] = []
    for href, label in parser.links:
        absolute_url = urljoin(index_url, href)
        path = urlparse(absolute_url).path.casefold()
        if "form-20/" not in path or not path.endswith(".pdf"):
            continue
        sources.append(Form20Source(_constituency_from_link(href, label), absolute_url))

    by_constituency = {source.constituency: source for source in sources}
    if len(by_constituency) != EXPECTED_CONSTITUENCIES:
        raise ValueError(
            f"Expected {EXPECTED_CONSTITUENCIES} Telangana parliamentary Form-20 PDFs, "
            f"found {len(by_constituency)}"
        )
    return sorted(by_constituency.values(), key=lambda source: source.constituency.casefold())


def fetch_form20_pdfs(output_dir: Path | None = None) -> list[tuple[Form20Source, Path]]:
    """Fetch all 17 official CEO Telangana PDFs and return source/path pairs."""
    response = requests.get(
        INDEX_URL,
        headers={"User-Agent": USER_AGENT},
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    sources = discover_form20_sources(response.text)

    destination_dir = Path(output_dir) if output_dir is not None else PDF_DIR
    destination_dir.mkdir(parents=True, exist_ok=True)
    downloaded: list[tuple[Form20Source, Path]] = []

    for source in sources:
        filename = Path(unquote(urlparse(source.url).path)).name
        if not filename:
            raise ValueError(f"Could not determine PDF filename for {source.url}")
        destination = destination_dir / filename

        pdf_response = requests.get(
            source.url,
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT,
        )
        pdf_response.raise_for_status()
        if not pdf_response.content.startswith(b"%PDF-"):
            raise ValueError(f"CEO Telangana returned a non-PDF response for {source.url}")
        destination.write_bytes(pdf_response.content)
        downloaded.append((source, destination))

    return downloaded


def fetch_form20_source_list() -> list[Form20Source]:
    """Read the live CEO index without downloading the PDFs."""
    response = requests.get(
        INDEX_URL,
        headers={"User-Agent": USER_AGENT},
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    return discover_form20_sources(response.text)
