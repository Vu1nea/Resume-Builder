"""Convert a single-page resume PDF to uniform Markdown using PyMuPDF line geometry.

Output shape:
    # Name
    contact line
    ## Section
    ### Entry title — right-aligned text (date/location)
    *italic subtitle* — *right-aligned text*
    - bullet
    - **Label**: skills line
"""
import sys
from collections import Counter
from pathlib import Path

import pymupdf

DEFAULT_RESUME = Path(__file__).with_name("Vinodh_Gnanakkan_Resume_US.pdf")
SEP = " — "
TITLE_RATIO = 1.8    # font size vs body text
HEADING_RATIO = 1.15
ROW_TOLERANCE = 3    # points; lines whose y0 differ less than this share a row
BOLD, ITALIC, MONO = 16, 2, 8


def style_of(span):
    f = span["flags"]
    return (bool(f & BOLD), bool(f & ITALIC), bool(f & MONO))


def render(spans, plain=False):
    """Spans -> inline Markdown. Whitespace-only spans take a neighbour's style so markers stay tight."""
    styled = []
    for i, s in enumerate(spans):
        st = style_of(s)
        if not any(c.isalnum() for c in s["text"]):  # whitespace/punctuation: never styled on its own
            nxt = next((style_of(n) for n in spans[i + 1:] if any(c.isalnum() for c in n["text"])), None)
            prev = styled[-1][1] if styled else None
            st = prev if prev == nxt else (False, False, False)
        styled.append((s["text"], st))

    merged = []
    for text, st in styled:
        if merged and merged[-1][1] == st:
            merged[-1][0] += text
        else:
            merged.append([text, st])

    out = ""
    for text, (b, i, m) in merged:
        core = text.strip()
        if plain or not core:
            out += text
            continue
        lead, trail = text[: len(text) - len(text.lstrip())], text[len(text.rstrip()):]
        if m:
            core = f"`{core}`"
        if i:
            core = f"*{core}*"
        if b:
            core = f"**{core}**"
        out += lead + core + trail
    return out


def extract_rows(page):
    """Return rows (top to bottom); each row is a list of segments (left to right), each a list of spans."""
    lines = [l for b in page.get_text("dict")["blocks"] for l in b.get("lines", []) if l["spans"]]
    lines.sort(key=lambda l: (l["bbox"][1], l["bbox"][0]))
    rows = []
    for l in lines:
        if rows and abs(rows[-1][0]["bbox"][1] - l["bbox"][1]) < ROW_TOLERANCE:
            rows[-1].append(l)
        else:
            rows.append([l])
    return [sorted(r, key=lambda l: l["bbox"][0]) for r in rows]


def convert(pdf_path):
    doc = pymupdf.open(pdf_path)
    rows = [r for page in doc for r in extract_rows(page)]

    sizes = Counter()
    for r in rows:
        for l in r:
            for s in l["spans"]:
                sizes[round(s["size"], 1)] += len(s["text"].strip())
    body = sizes.most_common(1)[0][0]

    blocks = []  # [kind, text (prefix for items), spans (items only)]; kinds: title, heading, entry, line, item, para
    item = None  # (x0, is_label) of the list item still accepting wrapped lines
    for row in rows:
        first = row[0]
        spans = first["spans"]
        x0 = first["bbox"][0]
        size = max(s["size"] for l in row for s in l["spans"])
        starts_bold = style_of(spans[0])[0]
        rest = next((s for s in spans if not style_of(s)[0] and s["text"].strip()), None)
        label = starts_bold and rest is not None and rest["text"].lstrip().startswith(":")

        if size >= body * TITLE_RATIO:
            blocks.append(["title", "# " + render(spans, plain=True).strip(), None])
            item = None
        elif size >= body * HEADING_RATIO:
            blocks.append(["heading", "## " + render(spans, plain=True).strip(), None])
            item = None
        elif item and len(row) == 1 and not label and (
            x0 >= item[0] + 5 if not item[1] else (x0 == item[0] and not starts_bold)
        ):
            blocks[-1][2] += [{"text": " ", "flags": 0}] + spans   # wrapped line of the previous item
        elif spans[0]["text"].strip() == "•":
            blocks.append(["item", "- ", spans[1:]])
            item = (x0, False)
        elif label:
            blocks.append(["item", "- ", spans])
            item = (x0, True)
        else:
            item = None
            if len(row) == 2:
                left, right = row
                if starts_bold:
                    blocks.append(["entry", "### " + render(left["spans"], plain=True).strip()
                                   + SEP + render(right["spans"], plain=True).strip(), None])
                else:
                    blocks.append(["line", render(left["spans"]).strip() + SEP + render(right["spans"]).strip(), None])
            elif starts_bold:
                blocks.append(["entry", "### " + render(spans, plain=True).strip(), None])
            else:
                blocks.append(["para", render(spans).strip(), None])

    out = ""
    for i, (kind, text, item_spans) in enumerate(blocks):
        if item_spans is not None:
            text += render(item_spans).strip()
        if i:
            out += "\n" if kind == "item" and blocks[i - 1][0] == "item" else "\n\n"
        out += text
    return out + "\n"


def main():
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_RESUME
    markdown = convert(src)
    out = src.with_suffix(".md")
    out.write_text(markdown, encoding="utf-8")
    print(markdown)
    print(f"Saved to {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
