"""Turn each downloaded letter (HTML or PDF) into clean paragraph text.

Writes data/text/YYYY.txt with one paragraph per line-pair (paragraphs are
separated by a blank line). Financial tables and page numbers are dropped,
since they are noise for quote mining.
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # run with python -I

from bs4 import BeautifulSoup
from pypdf import PdfReader

from common import RAW, TEXT

INDENT = re.compile(r"^ {4,}\S")
WIDE_GAP = re.compile(r"\S {3,}\S")
BLOCK_TAGS = ["p", "br", "h1", "h2", "h3", "h4", "h5", "div", "tr", "li", "table", "blockquote", "hr"]


SEP = "\u2029"  # paragraph separator sentinel
SOFT = "\u00ad"  # marks a line-end hyphen still to be resolved


def html_paragraphs(raw: bytes) -> list[str]:
    """HTML source indentation is meaningless, so paragraphs come from block
    tags; only <pre> blocks (early letters) use the line/indent rules."""
    soup = BeautifulSoup(raw, "html.parser")
    for t in soup(["script", "style", "head"]):
        t.decompose()
    for pre in soup.find_all("pre"):
        paras = to_paragraphs(pre.get_text().replace("\r", "").split("\n"))
        pre.replace_with(SEP + SEP.join(paras) + SEP)
    for t in soup.find_all(BLOCK_TAGS):
        t.insert_before(SEP)
    out = []
    for chunk in soup.get_text().split(SEP):
        chunk = re.sub(r"\s+", " ", chunk.replace("\xa0", " ")).strip()
        if chunk:
            out.append(chunk)
    return out


def pdf_lines(path: Path) -> list[str]:
    reader = PdfReader(path)
    lines: list[str] = []
    for page in reader.pages:
        page_lines = page.extract_text(extraction_mode="layout").split("\n")
        # Remove the page's left margin: the most common indent is body text.
        indents = Counter(len(l) - len(l.lstrip(" ")) for l in page_lines if l.strip())
        margin = indents.most_common(1)[0][0] if indents else 0
        for l in page_lines:
            lead = len(l) - len(l.lstrip(" "))
            lines.append(l[min(lead, margin):])
        lines.append("")  # page boundary
    return lines


def is_noise(line: str) -> bool:
    s = line.strip()
    if not s:
        return False
    if re.fullmatch(r"[\d\s\-–.]*", s):  # page numbers, rule lines
        return True
    if len(WIDE_GAP.findall(line.strip())) >= 2:  # table row (columns)
        return True
    if re.search(r"\.{5,}", s):  # dot leaders in tables
        return True
    return False


def to_paragraphs(lines: list[str]) -> list[str]:
    paras: list[list[str]] = [[]]
    for line in lines:
        line = line.replace("\xa0", " ").rstrip()
        if not line.strip() or INDENT.match(line) or set(line.strip()) <= {"*", " "}:
            paras.append([])
            if set(line.strip()) <= {"*", " "} and line.strip():
                paras[-1].append("* * *")
                paras.append([])
            if not line.strip():
                continue
        if is_noise(line):
            paras.append([])
            continue
        if INDENT.match(line) and paras[-1]:
            paras.append([])
        paras[-1].append(line.strip())

    out = []
    for p in paras:
        if not p:
            continue
        text = ""
        for piece in p:
            if text.endswith("-") and re.search(r"[a-z]-$", text) and piece[:1].islower():
                # Line-end hyphen: a split word ("busi-ness") or a real compound
                # ("bargain-purchase"). Marked here, decided in resolve_hyphens().
                text = text[:-1] + SOFT + piece
            else:
                text = f"{text} {piece}" if text else piece
        text = re.sub(r"\s+", " ", text).strip()
        if text and not (len(text) < 3 and not text.isalpha()):
            out.append(text)
    return out


def keep(p: str) -> bool:
    """Drop table remnants and stray fragments."""
    if p == "* * *":
        return True
    letters = sum(c.isalpha() for c in p)
    nonspace = sum(not c.isspace() for c in p)
    if nonspace == 0 or letters / nonspace < 0.6:
        return False
    return len(p.split()) >= 6 or p[-1] in ".!?:\"”"


# Sections written by someone other than Buffett; text from the heading on is cut.
OTHER_AUTHOR_HEADINGS = ("Vice Chairman’s Thoughts",)  # Munger's essay, 2014 letter


# Blocks of someone else's words inside a letter: paragraphs strictly between
# these two markers are cut. (2022: a list of Munger's sayings.)
OTHER_AUTHOR_BLOCKS = (("Here are a few of his thoughts", "And so it goes."),)


def drop_other_authors(paras: list[str]) -> list[str]:
    for i, p in enumerate(paras):
        if p.startswith(OTHER_AUTHOR_HEADINGS):
            paras = paras[:i]
            break
    for start, end in OTHER_AUTHOR_BLOCKS:
        s = next((i for i, p in enumerate(paras) if p.startswith(start)), None)
        e = next((i for i, p in enumerate(paras) if p.startswith(end)), None)
        if s is not None and e is not None and s < e:
            paras = paras[:s + 1] + paras[e:]
    return paras


def resolve_hyphens(letters: dict[str, list[str]]) -> None:
    """Join a line-end hyphenated word only if the joined form appears
    elsewhere in the letters; otherwise keep the hyphen."""
    vocab = Counter(w.lower() for paras in letters.values() for p in paras
                    for w in re.findall(r"[A-Za-z]+", p.replace(SOFT, "-")))
    def fix(m: re.Match) -> str:
        a, b = m.group(1), m.group(2)
        return a + b if vocab[(a + b).lower()] else f"{a}-{b}"
    for year, paras in letters.items():
        letters[year] = [re.sub(rf"([A-Za-z]+){SOFT}([A-Za-z]+)", fix, p).replace(SOFT, "-") for p in paras]


def main() -> None:
    TEXT.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((RAW / "manifest.json").read_text())
    letters: dict[str, list[str]] = {}
    for year in sorted(manifest, key=int):
        path = RAW / manifest[year]["file"]
        if path.suffix == ".html":
            paras = html_paragraphs(path.read_bytes())
        else:
            paras = to_paragraphs(pdf_lines(path))
        paras = [p for p in paras if keep(p)]
        letters[year] = drop_other_authors(paras)
    resolve_hyphens(letters)
    for year, paras in letters.items():
        (TEXT / f"{year}.txt").write_text("\n\n".join(paras) + "\n")
        words = sum(len(p.split()) for p in paras)
        print(f"{year}: {len(paras):>4} paragraphs  {words:>6,} words")


if __name__ == "__main__":
    main()
