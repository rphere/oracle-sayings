"""Keep only quotes that appear word-for-word in the letter, dedupe, and
write site/quotes.json for the front end.

A quote is matched after normalizing typography (curly quotes, dashes,
whitespace). The text published is the exact span from our copy of the
letter, so the site never shows the model's version of a quote.
"""
import json
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # run with python -I

from common import MINED, SITE, TOPICS, paragraphs, source_url

# Quotes removed by hand (matched by how they start), so reruns keep them out.
EXCLUDE = (
    "Sixty years ago, present management took control of Berkshire",
)

MIN_SCORE = 3
MAX_WORDS = 75
# Openers that point back to text the reader can't see.
DANGLING = re.compile(r"^(but|and|so|however|thus|therefore|this|that|these|those|such|it|he|they|nevertheless|instead|still)\b", re.I)
DUP_JACCARD = 0.6
DUP_CONTAINED = 0.85  # share of the shorter quote's words found in the longer
SEARCH_RADIUS = 3  # paragraphs either side of the one the model named

# One-to-one character mapping, so indices in the normalized text are valid
# in the original.
CHAR_MAP = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", "\xa0": " "})


def norm(s: str) -> str:
    return s.translate(CHAR_MAP).lower()


def locate(quote: str, paras: list[str], hint: int) -> tuple[int, str] | None:
    """Return (paragraph index, exact original span) or None."""
    q = norm(re.sub(r"\s+", " ", quote).strip().strip('"').strip())
    if len(q) < 20:
        return None
    order = [hint + d for r in range(SEARCH_RADIUS + 1) for d in ((0,) if r == 0 else (-r, r))]
    order += [i for i in range(len(paras)) if i not in order]
    for i in order:
        if not 0 <= i < len(paras):
            continue
        n = norm(paras[i])
        start = n.find(q)
        if start < 0:
            continue
        end = start + len(q)
        # reject matches that start or end in the middle of a word
        if (start > 0 and n[start - 1].isalnum()) or (end < len(n) and n[end].isalnum()):
            continue
        # Balance quotation marks the model left off at either end.
        if n[start:end].count('"') % 2:
            if end < len(n) and n[end] == '"':
                end += 1
            elif start > 0 and n[start - 1] == '"':
                start -= 1
        return i, paras[i][start:end]
    return None


def words(s: str) -> set[str]:
    return set(re.findall(r"[a-z']+", norm(s)))


def is_dup(a: set[str], b: set[str]) -> bool:
    """Same passage, or one quote mostly contained in the other."""
    inter = len(a & b)
    return inter / len(a | b) > DUP_JACCARD or inter / min(len(a), len(b)) > DUP_CONTAINED


def main() -> None:
    files = sorted(MINED.glob("*.json"))
    if not files:
        sys.exit("No mined letters yet. Run mine.py first.")
    kept, dropped, low, shape = [], [], 0, 0
    model = None
    for f in files:
        d = json.loads(f.read_text())
        year, model = d["year"], d["model"]
        paras = paragraphs(year)
        for q in d["quotes"]:
            if q["score"] < MIN_SCORE:
                low += 1
                continue
            text = q["quote"].strip()
            if (len(text.split()) > MAX_WORDS or text.endswith(":")
                    or DANGLING.match(text.lstrip("\"“(")) or len(re.findall(r"[.!?][\"”)]?(\s|$)", text)) > 3):
                shape += 1
                continue
            hit = locate(q["quote"], paras, q["paragraph"])
            if not hit:
                dropped.append((year, q["quote"]))
                continue
            i, exact = hit
            if exact.startswith(EXCLUDE):
                continue
            kept.append({"year": year, "topic": q["topic"], "quote": exact, "context": paras[i],
                         "para": i, "score": q["score"], "why": q["why"]})

    # Dedupe: same passage picked twice, or Buffett repeating himself across years.
    # On ties, prefer the thin topics (from the focused stories pass).
    kept.sort(key=lambda q: (-q["score"], q["topic"] not in ("stories", "charlie"), q["year"]))
    unique, dups = [], 0
    for q in kept:
        w = words(q["quote"])
        if any(is_dup(w, words(u["quote"])) for u in unique):
            dups += 1
            continue
        unique.append(q)

    unique.sort(key=lambda q: (q["year"], q["para"]))
    counters: dict[int, int] = {}
    urls: dict[int, str] = {}
    for q in unique:
        counters[q["year"]] = counters.get(q["year"], 0) + 1
        q["id"] = f"{q['year']}-{counters[q['year']]:02d}"
        q["url"] = urls.setdefault(q["year"], source_url(q["year"]))
        del q["para"]

    SITE.mkdir(parents=True, exist_ok=True)
    out = {
        "generated": date.today().isoformat(),
        "model": model,
        "topics": [{"id": k, "label": v[0]} for k, v in TOPICS.items()],
        "quotes": unique,
    }
    (SITE / "quotes.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))

    by_topic = {k: sum(q["topic"] == k for q in unique) for k in TOPICS}
    print(f"Kept {len(unique)} quotes from {len({q['year'] for q in unique})} letters "
          f"(dropped: {len(dropped)} not verbatim, {dups} duplicates, {low} score < {MIN_SCORE}, "
          f"{shape} too long or not standalone)")
    print("By topic:", ", ".join(f"{k} {n}" for k, n in by_topic.items()))
    if dropped:
        log = MINED.parent / "dropped.txt"
        log.write_text("\n\n".join(f"[{y}] {q}" for y, q in dropped))
        print(f"Unverifiable quotes logged to {log}")


if __name__ == "__main__":
    main()
