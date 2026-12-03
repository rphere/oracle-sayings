"""Download every Berkshire shareholder letter into data/raw/.

1977-2003 are HTML pages, but some are stubs that link to the real letter
(an HTML page or a PDF), which we follow. 2004+ are PDFs.
Writes data/raw/manifest.json: {year: {"url": ..., "file": ...}}.
"""
import json
import sys
import time
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent))  # run with python -I

import requests
from bs4 import BeautifulSoup

from common import BASE, RAW, YEARS

HEADERS = {"User-Agent": "Mozilla/5.0 (letters-archive-script)"}
STUB_MAX_CHARS = 3000  # a real letter is far longer than this


def get(url: str) -> requests.Response:
    r = requests.get(url, headers=HEADERS, timeout=60)
    r.raise_for_status()
    return r


def resolve(year: int) -> tuple[bytes, str, str]:
    """Return (content, url, ext) for a year's letter."""
    if year >= 2004:
        url = f"{BASE}{year}ltr.pdf"
        return get(url).content, url, "pdf"
    url = f"{BASE}{year}.html"
    r = get(url)
    soup = BeautifulSoup(r.content, "html.parser")
    if len(soup.get_text(" ", strip=True)) >= STUB_MAX_CHARS:
        return r.content, url, "html"
    links = [urljoin(url, a["href"]) for a in soup.find_all("a", href=True)]
    links = [l for l in links if "berkshirehathaway.com" in l and str(year) in l]
    for ext, suffixes in (("html", (".html", ".htm")), ("pdf", (".pdf",))):
        for link in links:
            if link.lower().endswith(suffixes):
                return get(link).content, link, ext
    raise RuntimeError(f"{year}: stub page with no usable letter link: {links}")


def main(force: bool = False) -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    manifest_path = RAW / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    for year in YEARS:
        if str(year) in manifest and (RAW / manifest[str(year)]["file"]).exists() and not force:
            continue
        content, url, ext = resolve(year)
        if ext == "pdf" and not content.startswith(b"%PDF"):
            raise RuntimeError(f"{year}: expected a PDF at {url}")
        name = f"{year}.{ext}"
        for old in RAW.glob(f"{year}.*"):
            old.unlink()
        (RAW / name).write_bytes(content)
        manifest[str(year)] = {"url": url, "file": name}
        manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True))
        print(f"{year}: {len(content):>8,} bytes  {url}")
        time.sleep(0.5)  # be polite
    print(f"{len(manifest)} letters in {RAW}")


if __name__ == "__main__":
    main(force="--force" in sys.argv)
