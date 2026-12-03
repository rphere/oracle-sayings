# Oracle Sayings

Warren Buffett's most memorable passages from 48 years of Berkshire Hathaway
shareholder letters (1977–2024), shown as a carousel tagged by year and topic.

Live: https://ravalip.com/oracle-sayings/

## How it's built

```
pipeline/fetch.py    download every letter (HTML or PDF), following stub pages
pipeline/extract.py  rebuild clean paragraphs; drop tables and Munger's own writing
pipeline/mine.py     GPT 5.6 Luna picks up to 12 quotes per letter, plus up to 4
                     stories/Charlie lines in a second pass (Batch API)
pipeline/verify.py   keep only word-for-word matches, dedupe, write site/quotes.json
pipeline/pages.py    one static page per year (site/letters/<year>/) for search engines
site/index.html      the whole front end: vanilla JS, no build step
```

The site never shows the model's version of a quote: `verify.py` finds each
quote in our copy of the letter and publishes that exact text.

## Run it

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
echo 'OPENAI_API_KEY=sk-...' > .env          # gitignored

.venv/bin/python -I pipeline/fetch.py
.venv/bin/python -I pipeline/extract.py
.venv/bin/python -I pipeline/mine.py --models          # confirm the model id
.venv/bin/python -I pipeline/mine.py --years 1987 2008  # try two letters
.venv/bin/python -I pipeline/mine.py --estimate         # token estimate for all 48
.venv/bin/python -I pipeline/mine.py --batch submit
.venv/bin/python -I pipeline/mine.py --batch collect    # once the batch finishes
# second, focused pass for stories and Charlie (the main pass under-picks them)
.venv/bin/python -I pipeline/mine.py --pass stories --batch submit
.venv/bin/python -I pipeline/mine.py --pass stories --batch collect
.venv/bin/python -I pipeline/verify.py
.venv/bin/python -I pipeline/pages.py

python3 -m http.server 8765 -d site   # http://localhost:8765
```

The letters are © Berkshire Hathaway Inc. Only short excerpts with links to the
originals are published here; the downloaded letters stay local (gitignored).
