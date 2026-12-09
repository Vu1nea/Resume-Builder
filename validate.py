"""Check that the Markdown produced by main.py is complete and uniformly formatted.

Usage: python validate.py [resume.md] [resume.pdf]
Exit code 1 if any ERROR is found. WARNINGs flag inconsistencies that come from the
resume's own wording (e.g. "Present" vs "PRESENT") rather than from the parser.
"""
import re
import sys
from collections import Counter
from pathlib import Path

import pymupdf

HERE = Path(__file__).parent
DEFAULT_MD = HERE / "Vinodh_Gnanakkan_Resume_US.md"
SEP = " — "
ENTRY = re.compile(r"^### .+ — .+$")
SUBTITLE = re.compile(r"^\*[^*].*\* — \*.+\*$")
LABELLED = re.compile(r"^- \*\*[^*]+\*\*: \S")
CONTACT_JUNK = re.compile(r"_\|_|<u>|</u>|^>|•|\*\|\*")
MONTH = re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?")
WORDS = re.compile(r"\w+")


def words(text):
    return Counter(w.lower() for w in WORDS.findall(text))


def check_structure(lines, errors):
    if not lines or not re.match(r"^# [^#]", lines[0]):
        errors.append("line 1 must be the '# Name' heading")
    if sum(1 for l in lines if re.match(r"^# [^#]", l)) != 1:
        errors.append("expected exactly one '# ' heading")
    nonblank = [l for l in lines if l.strip()]
    if len(nonblank) > 1 and "@" not in nonblank[1]:
        errors.append("contact line (with an email) should directly follow the name")
    if "\n\n\n" in "\n".join(lines):
        errors.append("more than one consecutive blank line")

    for n, l in enumerate(lines, 1):
        if CONTACT_JUNK.search(l):
            errors.append(f"line {n}: stray artefact (blockquote, '•', '_|_', <u>, *|*): {l[:60]}")
        if re.match(r"^\s+[-*] ", l):
            errors.append(f"line {n}: indented bullet")
        if re.match(r"^\s*[*+] ", l):
            errors.append(f"line {n}: bullet must use '- '")
        if l.rstrip() != l:
            errors.append(f"line {n}: trailing whitespace")
        if "**" in l and l.count("**") % 2:
            errors.append(f"line {n}: unbalanced '**'")


def sections(lines):
    """{section title: [entries]} where an entry is (heading line or None, [body lines])."""
    result, entries, entry = {}, None, None
    for l in lines:
        if l.startswith("## "):
            entries = result.setdefault(l[3:], [])
            entry = None
        elif entries is not None and l.strip():
            if l.startswith("### "):
                entry = (l, [])
                entries.append(entry)
            else:
                if entry is None:
                    entry = (None, [])
                    entries.append(entry)
                entry[1].append(l)
    return result


def check_sections(secs, errors, warnings):
    if not secs:
        errors.append("no '## ' sections found")
    for title, entries in secs.items():
        if not entries:
            errors.append(f"section '{title}' is empty")
            continue
        titled = [e for e in entries if e[0]]
        for head, body in titled:
            if not ENTRY.match(head):
                errors.append(f"[{title}] entry heading missing '{SEP.strip()}' right-hand part: {head}")
            if not body:
                errors.append(f"[{title}] entry has no content: {head}")
        # Entries within a section must share a shape: optional subtitle line, then bullets.
        shapes = {
            tuple("subtitle" if SUBTITLE.match(b) else "bullet" if b.startswith("- ") else "text" for b in body[:1])
            for _, body in titled
        }
        if len(shapes) > 1:
            errors.append(f"[{title}] entries are not uniform: first body line differs ({sorted(map(str, shapes))})")
        for head, body in titled:
            for b in body:
                if not (SUBTITLE.match(b) or b.startswith("- ")):
                    errors.append(f"[{title}] unexpected line type under '{head[4:40]}': {b[:50]}")
        # Untitled bodies (Skills): every line must be '- **Label**: values'.
        for head, body in entries:
            if head is None:
                for b in body:
                    kind = LABELLED if title.lower().startswith("skill") else re.compile(r"^- ")
                    if not kind.match(b):
                        errors.append(f"[{title}] line is not in the expected list format: {b[:60]}")


def check_source_consistency(lines, warnings):
    entries = [l for l in lines if l.startswith("### ") or SUBTITLE.match(l)]
    dates = [l.split(SEP)[-1].strip("*") for l in entries]
    present = {m for d in dates for m in re.findall(r"\bpresent\b", d, re.I)}
    if len(present) > 1:
        warnings.append(f"'Present' is written inconsistently: {sorted(present)}")
    months = {m.group(0) for d in dates for m in MONTH.finditer(d)}
    abbreviated = {m for m in months if m.endswith(".")}
    full = {m for m in months if not m.endswith(".") and len(m) > 3}
    if abbreviated and full:
        warnings.append(f"month style mixes abbreviated {sorted(abbreviated)} and full {sorted(full)}")
    bullets = [l for l in lines if l.startswith("- ") and not LABELLED.match(l)]
    ends = {l.rstrip().endswith(".") for l in bullets}
    if len(ends) > 1:
        missing = [l[2:45] for l in bullets if not l.rstrip().endswith(".")]
        warnings.append(f"bullets inconsistently end with a period; missing on: {missing}")


def check_completeness(md_text, pdf_path, errors):
    pdf_text = "".join(page.get_text() for page in pymupdf.open(pdf_path))
    src, out = words(pdf_text), words(md_text)
    missing, extra = src - out, out - src
    if missing:
        errors.append(f"words in PDF but not in Markdown: {dict(missing)}")
    if extra:
        errors.append(f"words in Markdown but not in PDF: {dict(extra)}")


def main():
    md_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_MD
    pdf_path = Path(sys.argv[2]) if len(sys.argv) > 2 else md_path.with_suffix(".pdf")
    md = md_path.read_text(encoding="utf-8")
    lines = md.splitlines()

    errors, warnings = [], []
    check_structure(lines, errors)
    secs = sections(lines)
    check_sections(secs, errors, warnings)
    check_source_consistency(lines, warnings)
    check_completeness(md, pdf_path, errors)

    for w in warnings:
        print(f"WARNING: {w}")
    for e in errors:
        print(f"ERROR: {e}")
    print(f"{len(errors)} error(s), {len(warnings)} warning(s) — {md_path.name}")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
