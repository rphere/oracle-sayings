"""Shared paths and helpers."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW = DATA / "raw"
TEXT = DATA / "text"
MINED = DATA / "mined"
SITE = ROOT / "site"

BASE = "https://www.berkshirehathaway.com/letters/"
YEARS = list(range(1977, 2025))


def source_url(year: int) -> str:
    """Public URL of the letter, for linking from the site (from fetch.py's manifest)."""
    import json
    return json.loads((RAW / "manifest.json").read_text())[str(year)]["url"]


def paragraphs(year: int) -> list[str]:
    """The letter's paragraphs, as written by extract.py."""
    text = (TEXT / f"{year}.txt").read_text()
    return [p for p in text.split("\n\n") if p.strip()]


# id -> (label, what belongs in it). Shared by the mining prompt and the site.
TOPICS = {
    "life": ("Life & Character",
             "integrity, reputation, friendship, happiness, kindness, how to live and whom to admire"),
    "business": ("Business & Moats",
                 "what makes a great business: durable competitive advantage, pricing power, brands, economics of good vs bad businesses"),
    "investing": ("Investing & Markets",
                  "Mr. Market, intrinsic value, margin of safety, temperament, fear and greed, index funds, speculation, risk"),
    "capital": ("Capital Allocation & Management",
                "buybacks, dividends, acquisitions, incentives, accounting honesty, boards, how Berkshire is run and why"),
    "mistakes": ("Mistakes & Humility",
                 "Buffett owning up to his own errors and what he learned from them"),
    "stories": ("Anecdotes & Stories",
                "memorable stories about people and companies: Mrs. B, See's Candies, GEICO, the textile mill, managers he admired"),
    "charlie": ("On Charlie",
                "what Buffett says about Charlie Munger: his influence, wisdom, partnership"),
    "wit": ("Wit & Wisdom",
            "memorable one-liners, aphorisms and humor that stand on their own"),
    "america": ("America & Optimism",
                "faith in America's future, long-term optimism, the American tailwind"),
}
