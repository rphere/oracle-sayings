"""Ask the model for the best quotes in each letter.

  python -I pipeline/mine.py --models               # confirm the model id exists
  python -I pipeline/mine.py --years 1987 2008      # sync run on a few letters
  python -I pipeline/mine.py --estimate             # extrapolate tokens for all letters
  python -I pipeline/mine.py --batch submit         # Batch API for every unmined year
  python -I pipeline/mine.py --batch collect        # fetch finished batch results

Output: data/mined/YYYY.json = {"year", "model", "usage", "quotes": [...]}.
Each quote: {topic, quote, paragraph, why, score}. `paragraph` indexes the
numbered paragraphs we send, so the context text comes from our own copy.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # run with python -I

import llm
from common import DATA, MINED, TOPICS, YEARS, paragraphs

BATCH_DIR = DATA / "batch"
MAX_QUOTES = 12

SYSTEM = f"""You are curating the most quotable passages from Warren Buffett's annual letters to Berkshire Hathaway shareholders, for a website that shows them one at a time, tagged with the year.

Topics (use the id):
{chr(10).join(f"- {k}: {label} — {desc}" for k, (label, desc) in TOPICS.items())}

You receive one letter as numbered paragraphs like "[12] text...". Pick up to {MAX_QUOTES} passages that would make a reader stop and think. Rules:
1. Copy the quote EXACTLY, character for character, from a single paragraph: same words, spelling and punctuation. Never paraphrase, never join text from two paragraphs, never use ellipses to skip words.
2. A quote is 1 to 3 consecutive full sentences, at most 60 words. Shorter is better: the single sentence that carries the idea beats the paragraph around it.
3. It must stand alone for a reader who has not seen the letter. Do NOT start with a word that points back to earlier text ("But", "And", "So", "However", "Thus", "Therefore", "This", "That", "These", "Such", "It", "He", "They"), and never end on a colon. Start where the idea starts.
4. Prefer timeless insight over that year's results. Skip sentences that are mainly numbers, accounting detail, or annual-meeting logistics.
5. Only Buffett's own words. A line he credits to someone else (e.g. Ben Graham) is fine if he wrote it into his own sentence.
6. `paragraph` is the number of the paragraph the quote comes from.
7. `why` is one short sentence on why the passage matters.
8. `score` is 1-5 and must be calibrated: 5 = one of the most famous, widely quoted lines in all of Buffett's letters (most letters have zero or one); 4 = sharp and memorable; 3 = solid. Do not give everything a 5.
9. Fewer, better quotes beat filler: return fewer than {MAX_QUOTES} if the letter has fewer great ones. Don't miss the letter's most famous lines.
"""

def schema(topics: list[str]) -> dict:
    return {
    "type": "object",
    "properties": {
        "quotes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "topic": {"type": "string", "enum": topics},
                    "quote": {"type": "string"},
                    "paragraph": {"type": "integer"},
                    "why": {"type": "string"},
                    "score": {"type": "integer"},
                },
                "required": ["topic", "quote", "paragraph", "why", "score"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["quotes"],
    "additionalProperties": False,
    }


STORIES_SYSTEM = f"""You are curating passages from Warren Buffett's annual letters to Berkshire Hathaway shareholders for a website that shows them one at a time, tagged with the year. This pass looks ONLY for two kinds of passage:

- stories: {TOPICS["stories"][1]}. A vivid moment from a story: a person's remarkable act or saying, how a deal was struck, an episode that reveals character. It should still make sense on its own.
- charlie: {TOPICS["charlie"][1]}. Anything Buffett says about Charlie Munger, or a Munger saying Buffett passes on.

You receive one letter as numbered paragraphs like "[12] text...". Pick up to 4 passages. Return none if the letter has no good ones. Rules:
1. Copy the quote EXACTLY, character for character, from a single paragraph: same words, spelling and punctuation. Never paraphrase, never join text from two paragraphs, never use ellipses to skip words.
2. A quote is 1 to 3 consecutive full sentences, at most 60 words.
3. It must stand alone for a reader who has not seen the letter. Do NOT start with a word that points back to earlier text ("But", "And", "So", "However", "Thus", "Therefore", "This", "That", "These", "Such", "It", "He", "They"), and never end on a colon. Name the person rather than starting with a pronoun.
4. Only Buffett's own words. A line he credits to someone else (e.g. Charlie or Mrs. B) is fine if he wrote it into his own sentence.
5. `paragraph` is the number of the paragraph the quote comes from.
6. `why` is one short sentence on why the passage matters.
7. `score` is 1-5 and calibrated: 5 = famous; 4 = sharp and memorable; 3 = solid. Do not give everything a 5.
"""

# name -> (system prompt, allowed topics, output file suffix)
PASSES = {
    "main": (SYSTEM, list(TOPICS), ""),
    "stories": (STORIES_SYSTEM, ["stories", "charlie"], ".stories"),
}
PASS = "main"


def out_path(year: int) -> Path:
    return MINED / f"{year}{PASSES[PASS][2]}.json"


def user_prompt(year: int) -> str:
    numbered = "\n\n".join(f"[{i}] {p}" for i, p in enumerate(paragraphs(year)))
    return f"Letter for the year {year}:\n\n{numbered}"


def body(year: int) -> dict:
    system, topics, _ = PASSES[PASS]
    return llm.chat_body(system, user_prompt(year), schema(topics))


def save(year: int, content: str, usage: dict) -> int:
    quotes = llm.parse(content)["quotes"]
    MINED.mkdir(parents=True, exist_ok=True)
    out = {"year": year, "model": llm.MODEL, "usage": usage, "quotes": quotes}
    out["pass"] = PASS
    out_path(year).write_text(json.dumps(out, indent=2, ensure_ascii=False))
    return len(quotes)


def run_sync(years: list[int]) -> None:
    c = llm.client()
    for year in years:
        r = c.chat.completions.create(**body(year))
        choice = r.choices[0]
        if choice.finish_reason != "stop":
            print(f"{year}: finish_reason={choice.finish_reason}, skipping")
            continue
        usage = r.usage.model_dump() if r.usage else {}
        n = save(year, choice.message.content, usage)
        print(f"{year}: {n} quotes  in={usage.get('prompt_tokens')} out={usage.get('completion_tokens')}")


def estimate() -> None:
    """Extrapolate total tokens from the letters already mined, by word count."""
    done = [json.loads(out_path(y).read_text()) for y in YEARS if out_path(y).exists()]
    done = [d for d in done if d.get("usage")]
    if not done:
        sys.exit("Mine a couple of letters first: --years 1987 2008")
    words = {y: sum(len(p.split()) for p in paragraphs(y)) for y in YEARS}
    w_done = sum(words[d["year"]] for d in done)
    tin = sum(d["usage"]["prompt_tokens"] for d in done)
    tout = sum(d["usage"]["completion_tokens"] for d in done)
    w_all = sum(words.values())
    print(f"From {len(done)} letters ({w_done:,} words): {tin:,} input / {tout:,} output tokens")
    print(f"All {len(YEARS)} letters ({w_all:,} words), estimated: "
          f"{tin * w_all / w_done:,.0f} input / {tout * len(YEARS) / len(done):,.0f} output tokens")
    print("Multiply by the model's per-token prices (the Batch API is cheaper) for the cost.")


def batch_submit() -> None:
    todo = [y for y in YEARS if not out_path(y).exists()]
    if not todo:
        sys.exit("Every year is already mined.")
    BATCH_DIR.mkdir(parents=True, exist_ok=True)
    jsonl = BATCH_DIR / f"requests-{PASS}.jsonl"
    with jsonl.open("w") as f:
        for y in todo:
            f.write(json.dumps({"custom_id": str(y), "method": "POST",
                                "url": "/v1/chat/completions", "body": body(y)}) + "\n")
    c = llm.client()
    upload = c.files.create(file=jsonl.open("rb"), purpose="batch")
    batch = c.batches.create(input_file_id=upload.id, endpoint="/v1/chat/completions",
                             completion_window="24h")
    state_path().write_text(json.dumps({"batch_id": batch.id, "years": todo}))
    print(f"Submitted batch {batch.id} for {len(todo)} letters. Run --batch collect later.")


def state_path() -> Path:
    # The first (main) run predates per-pass state files, so keep its name.
    return BATCH_DIR / ("state.json" if PASS == "main" else f"state-{PASS}.json")


def batch_collect() -> None:
    state = json.loads(state_path().read_text())
    c = llm.client()
    batch = c.batches.retrieve(state["batch_id"])
    print(f"Batch {batch.id}: {batch.status}  {batch.request_counts}")
    if batch.status != "completed":
        return
    lines = c.files.content(batch.output_file_id).text.splitlines()
    for line in lines:
        row = json.loads(line)
        year = int(row["custom_id"])
        resp = (row.get("response") or {}).get("body") or {}
        choices = resp.get("choices") or []
        if row.get("error") or not choices or choices[0].get("finish_reason") != "stop":
            print(f"{year}: failed ({row.get('error') or (choices[0].get('finish_reason') if choices else 'no output')})")
            continue
        n = save(year, choices[0]["message"]["content"], resp.get("usage", {}))
        print(f"{year}: {n} quotes")
    if batch.error_file_id:
        print("Some requests errored; rerun --batch submit to retry the missing years.")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", action="store_true")
    ap.add_argument("--years", type=int, nargs="+")
    ap.add_argument("--estimate", action="store_true")
    ap.add_argument("--batch", choices=["submit", "collect"])
    ap.add_argument("--show-prompt", type=int, metavar="YEAR")
    ap.add_argument("--pass", dest="pass_", choices=list(PASSES), default="main",
                    help="main = all topics; stories = a focused pass for stories and Charlie")
    a = ap.parse_args()
    global PASS
    PASS = a.pass_
    if a.models:
        ids = sorted(m.id for m in llm.client().models.list())
        print("\n".join(i for i in ids if "luna" in i or "5.6" in i) or "\n".join(ids))
        print(f"\nConfigured MODEL = {llm.MODEL!r}: {'found' if llm.MODEL in ids else 'NOT FOUND'}")
    elif a.show_prompt:
        print(PASSES[PASS][0], "\n---\n", user_prompt(a.show_prompt)[:3000])
    elif a.years:
        run_sync(a.years)
    elif a.estimate:
        estimate()
    elif a.batch == "submit":
        batch_submit()
    elif a.batch == "collect":
        batch_collect()
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
