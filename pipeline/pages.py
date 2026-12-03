"""Build one static, crawlable page per letter year, plus the year links on the main page.

Reads site/quotes.json and writes:
  site/letters/<year>/index.html   every quote from that year's letter, as plain HTML
  site/index.html                  refreshes the year links between the YEARS markers

Search engines see these pages as ordinary text, so a search like
"Buffett 1987 letter quotes" can land on the right year. Re-run after verify.py.

    .venv/bin/python -I pipeline/pages.py
"""
import html
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
BASE = "https://ravalip.com/oracle-sayings/"

COLORS = {
    "life": "#d0784a", "business": "#5fa37c", "investing": "#5b8fc4", "capital": "#9a7bd0",
    "mistakes": "#d06060", "stories": "#d4a94f", "charlie": "#5fb0b0", "wit": "#d27aa2", "america": "#7f93d6",
}

e = lambda s: html.escape(str(s), quote=True)


def page(year, quotes, labels, prev_year, next_year):
    url = f"{BASE}letters/{year}/"
    letter_url = quotes[0]["url"]
    first = quotes[0]["quote"]
    desc = f"{len(quotes)} memorable passages from Warren Buffett's {year} letter to Berkshire Hathaway shareholders, including: “{first}”"
    if len(desc) > 300:
        desc = desc[:297].rsplit(" ", 1)[0] + "…”"
    title = f"Warren Buffett's {year} Shareholder Letter: Best Quotes · The Oracle, in His Own Words"

    ld = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": f"Best quotes from Warren Buffett's {year} letter to shareholders",
        "url": url,
        "description": desc,
        "isPartOf": {"@type": "WebSite", "name": "The Oracle, in His Own Words", "url": BASE},
        "about": [
            {"@type": "Person", "name": "Warren Buffett", "sameAs": "https://en.wikipedia.org/wiki/Warren_Buffett"},
            {"@type": "Organization", "name": "Berkshire Hathaway", "url": "https://www.berkshirehathaway.com/"},
        ],
        "creator": {"@type": "Person", "name": "Ravali Pochampally", "url": "https://ravalip.com/"},
        "breadcrumb": {
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "The Oracle, in His Own Words", "item": BASE},
                {"@type": "ListItem", "position": 2, "name": f"{year} letter", "item": url},
            ],
        },
        "hasPart": [
            {"@type": "Quotation", "text": q["quote"],
             "creator": {"@type": "Person", "name": "Warren Buffett"},
             "isBasedOn": q["url"]}
            for q in quotes
        ],
    }

    items = "\n".join(
        f"""      <li class="q" style="--c:{COLORS.get(q['topic'], '#d4a94f')}">
        <span class="tag">{e(labels.get(q['topic'], q['topic']))}</span>
        <blockquote><p>{e(q['quote'])}</p></blockquote>
        <a class="see" href="../../#q={e(q['id'])}">See it in the carousel →</a>
      </li>"""
        for q in quotes
    )
    prev_link = f'<a href="../{prev_year}/">← {prev_year}</a>' if prev_year else "<span></span>"
    next_link = f'<a href="../{next_year}/">{next_year} →</a>' if next_year else "<span></span>"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{e(title)}</title>
  <meta name="description" content="{e(desc)}">
  <link rel="canonical" href="{url}">
  <link rel="icon" href="../../favicon.svg" type="image/svg+xml">
  <meta name="theme-color" content="#14110d">
  <meta property="og:type" content="article">
  <meta property="og:title" content="Warren Buffett's {year} letter: best quotes">
  <meta property="og:description" content="{e(desc)}">
  <meta property="og:url" content="{url}">
  <meta property="og:image" content="{BASE}og-card.png">
  <meta name="twitter:card" content="summary_large_image">
  <script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Fraunces:ital,opsz,wght@0,9..144,300..700;1,9..144,300..600&family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
  <style>
    :root {{ --ink:#14110d; --text:#efe7d6; --muted:#a39780; --gold:#d4a94f; --line:rgba(239,231,214,.12);
             --serif:"Fraunces",Georgia,serif; --sans:"Inter",-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; }}
    * {{ box-sizing: border-box; }}
    body {{ margin:0; background:var(--ink); color:var(--text); font:16px/1.65 var(--sans); }}
    a {{ color:var(--gold); text-decoration:none; }} a:hover {{ text-decoration:underline; }}
    .wrap {{ max-width:780px; margin:0 auto; padding:40px 24px 64px; }}
    .crumb {{ font-size:.85rem; color:var(--muted); }} .crumb a {{ color:var(--muted); }}
    .eyebrow {{ margin:36px 0 8px; color:var(--gold); font-size:.78rem; letter-spacing:.14em; text-transform:uppercase; }}
    h1 {{ font-family:var(--serif); font-weight:500; font-size:clamp(2rem,5vw,3rem); line-height:1.1; margin:0 0 14px; }}
    h1 em {{ color:var(--gold); }}
    .lede {{ color:var(--muted); margin:0 0 8px; }}
    .q-list {{ list-style:none; margin:36px 0 0; padding:0; }}
    .q {{ padding:22px 0 22px 20px; border-top:1px solid var(--line); border-left:3px solid var(--c); margin-bottom:2px; }}
    .tag {{ font-size:.72rem; letter-spacing:.1em; text-transform:uppercase; color:var(--c); font-weight:600; }}
    blockquote {{ margin:6px 0 8px; }}
    blockquote p {{ margin:0; font-family:var(--serif); font-size:1.22rem; line-height:1.5; }}
    .see {{ font-size:.85rem; color:var(--muted); }}
    .pager {{ display:flex; justify-content:space-between; margin-top:40px; padding-top:20px; border-top:1px solid var(--line); font-weight:600; }}
    footer {{ margin-top:40px; color:var(--muted); font-size:.85rem; text-align:center; }}
    footer p {{ margin:6px 0; }}
  </style>
</head>
<body>
  <div class="wrap">
    <p class="crumb"><a href="../../">← The Oracle, in his own words</a></p>
    <p class="eyebrow">Berkshire Hathaway shareholder letter · {year}</p>
    <h1>Warren Buffett's <em>{year}</em> letter, in his own words</h1>
    <p class="lede">{len(quotes)} passages worth keeping from Buffett's {year} letter to Berkshire Hathaway shareholders. Every quote is word for word from the letter.</p>
    <p class="lede"><a href="{e(letter_url)}" target="_blank" rel="noopener">Read the full {year} letter ↗</a></p>

    <ol class="q-list">
{items}
    </ol>

    <nav class="pager" aria-label="Other years">{prev_link}<a href="../../">All years</a>{next_link}</nav>

    <footer>
      <p>All words © Berkshire Hathaway Inc. Read the full letters at <a href="https://www.berkshirehathaway.com/letters/letters.html" target="_blank" rel="noopener">berkshirehathaway.com</a>.</p>
      <p>Made by <a href="https://ravalip.com/">Ravali Pochampally</a></p>
    </footer>
  </div>
</body>
</html>
"""


def main():
    data = json.loads((SITE / "quotes.json").read_text())
    labels = {t["id"]: t["label"] for t in data["topics"]}
    by_year = defaultdict(list)
    for q in data["quotes"]:
        by_year[q["year"]].append(q)
    years = sorted(by_year)

    for i, y in enumerate(years):
        out = SITE / "letters" / str(y) / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        prev_y = years[i - 1] if i > 0 else None
        next_y = years[i + 1] if i + 1 < len(years) else None
        out.write_text(page(y, by_year[y], labels, prev_y, next_y))

    # Year links on the main page, so crawlers (and people) can reach every year page.
    links = " · ".join(f'<a href="letters/{y}/">{y}</a>' for y in years)
    block = f'<!-- YEARS:START -->\n    <p class="years">Quotes by letter: {links}</p>\n    <!-- YEARS:END -->'
    index = SITE / "index.html"
    text = index.read_text()
    text, n = re.subn(r"<!-- YEARS:START -->.*?<!-- YEARS:END -->", block, text, flags=re.S)
    if n != 1:
        raise SystemExit("YEARS markers not found in site/index.html")
    index.write_text(text)

    print(f"wrote {len(years)} year pages, {sum(len(v) for v in by_year.values())} quotes")


if __name__ == "__main__":
    main()
