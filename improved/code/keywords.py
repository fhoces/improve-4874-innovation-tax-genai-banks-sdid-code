"""The keyword dictionary of Section 4.2, read from the paper's text at run time, and the count of eq. 22.

No term is typed here: the quoted terms between two phrases of Section 4.2 (settings keyword_section_start and _end)
are taken from the text copy of the paper. Line-end hyphens of the text copy are joined ("Chat-" + "GPT").
"""
import html
import re

QUOTED = re.compile(r"\u201c([^\u201d]+)\u201d")


def read_terms(paper_path, start, end):
    text = open(paper_path, encoding="utf-8", errors="replace").read()
    text = re.sub(r"\s+", " ", re.sub(r"-\n", "", text))
    i = text.find(start)
    j = text.find(end, i)
    if i < 0 or j < 0:
        raise SystemExit(f"keyword passage not found in {paper_path}: '{start}' ... '{end}'")
    passage = text[i:j]
    terms = []
    for t in QUOTED.findall(passage):
        t = t.strip().rstrip(",.;").strip()
        if t and t not in terms:
            terms.append(t)
    return terms


TAG = re.compile(r"<[^>]+>")


def clean_text(raw):
    """HTML tags out (as a space), entities decoded, non-breaking spaces and all white space collapsed."""
    t = TAG.sub(" ", raw)
    t = html.unescape(t).replace("\xa0", " ")
    return re.sub(r"\s+", " ", t)


def patterns(terms, mode):
    out = []
    for term in terms:
        body = r"\s+".join(re.escape(w) for w in term.split(" "))
        if mode == "substring":
            p = body
        elif mode == "word":
            p = r"(?<![A-Za-z0-9])" + body + r"(?![A-Za-z0-9])"
        elif mode == "word_plural":
            p = r"(?<![A-Za-z0-9])" + body + r"(?:s|es)?(?![A-Za-z0-9])"
        else:
            raise SystemExit(f"unknown match_mode {mode}")
        out.append(re.compile(p, re.IGNORECASE))
    return out


def count_mentions(text, pats):
    """GenAI Mentions of eq. 22: the sum over terms of their counts in the cleaned text."""
    return sum(len(p.findall(text)) for p in pats)
