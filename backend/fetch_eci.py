#!/usr/bin/env python3
"""Fetch Election Commission of India Form-20 PDF files.

The ECI website exposes Form-20 links through result pages and PDFs. This script
can fetch a direct PDF URL or discover PDF links on an ECI results page.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterable
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen


DEFAULT_OUTPUT_DIR = Path("data/form20")
USER_AGENT = (
    "Mozilla/5.0 (compatible; SecunderabadWarroom/1.0; "
    "+https://github.com/ruthvikmohan/secunderabad-warroom)"
)
PDF_PATTERN = re.compile(rb"%PDF-")
LINK_PATTERN = re.compile(r"(?i)(form[-_ ]*20|form20)")


class LinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "a":
            href = dict(attrs).get("href")
            self._href = href
            self._text = []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._href:
            self.links.append((self._href, " ".join(self._text).strip()))
            self._href = None
            self._text = []


def fetch_bytes(url: str, timeout: int = 45, retries: int = 3) -> bytes:
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            request = Request(url, headers={"User-Agent": USER_AGENT})
            with urlopen(request, timeout=timeout) as response:
                return response.read()
        except Exception as exc:
            last_error = exc
            if attempt + 1 < retries:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"Failed to fetch {url}: {last_error}")


def discover_pdf_urls(page_url: str, timeout: int = 45) -> list[str]:
    html = fetch_bytes(page_url, timeout=timeout).decode("utf-8", errors="replace")
    parser = LinkParser()
    parser.feed(html)

    candidates: list[str] = []
    for href, text in parser.links:
        absolute = urljoin(page_url, href)
        path = urlparse(absolute).path.lower()
        if ".pdf" in path or LINK_PATTERN.search(href) or LINK_PATTERN.search(text):
            candidates.append(absolute)

    return list(dict.fromkeys(candidates))


def safe_filename(url: str, index: int) -> str:
    name = Path(urlparse(url).path).name
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip(".-")
    if not name:
        name = f"form20-{index:03d}.pdf"
    elif not name.lower().endswith(".pdf"):
        name += ".pdf"
    return name


def download_pdfs(
    urls: Iterable[str],
    output_dir: Path,
    timeout: int = 45,
    retries: int = 3,
) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []

    for index, url in enumerate(urls, start=1):
        destination = output_dir / safe_filename(url, index)
        try:
            content = fetch_bytes(url, timeout=timeout, retries=retries)
            if not PDF_PATTERN.match(content[:1024]):
                print(f"Skipping non-PDF response: {url}", file=sys.stderr)
                continue
            destination.write_bytes(content)
            saved.append(destination)
            print(f"Downloaded {destination}")
        except Exception as exc:
            print(f"Failed {url}: {exc}", file=sys.stderr)

    return saved


def fetch_form20_pdfs(output_dir: Path | None = None) -> list[Path]:
    """Fetch PDFs configured by ECI_FORM20_URL for the pipeline."""
    page_url = os.environ.get("ECI_FORM20_URL", "").strip()
    if not page_url:
        raise RuntimeError(
            "Set the ECI_FORM20_URL repository variable to an ECI Form-20 "
            "page or direct PDF URL"
        )

    destination = output_dir or (Path(__file__).resolve().parents[1] / "data" / "form20")
    if urlparse(page_url).path.lower().endswith(".pdf"):
        urls = [page_url]
    else:
        urls = discover_pdf_urls(page_url)

    if not urls:
        raise RuntimeError("No Form-20 PDF links found")
    return download_pdfs(urls, destination)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Auto-fetch ECI Form-20 PDF files")
    parser.add_argument("--url", required=True, help="ECI results page or direct PDF URL")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--timeout", type=int, default=45)
    parser.add_argument("--retries", type=int, default=3)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    page_url = args.url.strip()
    try:
        if urlparse(page_url).path.lower().endswith(".pdf"):
            urls = [page_url]
        else:
            urls = discover_pdf_urls(page_url, timeout=args.timeout)

        if not urls:
            print("No Form-20 PDF links found", file=sys.stderr)
            return 1

        saved = download_pdfs(
            urls,
            output_dir=args.output,
            timeout=args.timeout,
            retries=args.retries,
        )
        return 0 if saved else 1
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
