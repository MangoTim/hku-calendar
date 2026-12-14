"""Verify a generated .docx: zip validity, code-block overflow, token coverage."""
import re
import sys
import zipfile
from pathlib import Path

from docx import Document

HERE = Path(__file__).parent
USABLE_PT = 16.6 / 2.54 * 72.0  # A4 minus 2.2cm margins, in points


def norm(s: str) -> str:
    s = s.replace("\\|", "|").replace("\\`", "`")
    s = s.replace("`", "").replace("**", "").replace("*", "")
    s = re.sub(r"\[(.*?)\]\(.*?\)", r"\1", s)
    s = re.sub(r"[—–]", "-", s)
    return re.sub(r"\s+", " ", s).strip().lower()


def code_blocks(md: str):
    out = []
    lines = md.split("\n")
    i = 0
    while i < len(lines):
        if lines[i].lstrip().startswith("```"):
            i += 1
            buf = []
            while i < len(lines) and not lines[i].lstrip().startswith("```"):
                buf.append(lines[i])
                i += 1
            out.append("\n".join(buf))
        i += 1
    return out


def all_paragraphs(doc):
    """Body paragraphs plus every paragraph inside every table cell."""
    yield from doc.paragraphs
    for t in doc.tables:
        for row in t.rows:
            for c in row.cells:
                yield from c.paragraphs


def check(md_name: str):
    md_path = HERE / md_name
    docx_path = md_path.with_suffix(".docx")
    md = re.sub(r"<!--.*?-->", "", md_path.read_text(encoding="utf-8"), flags=re.S)

    print(f"=== {docx_path.name} ===")

    with zipfile.ZipFile(docx_path) as z:
        bad = z.testzip()
        parts = len(z.namelist())
    print(
        f"  zip: {'OK' if bad is None else 'CORRUPT ' + bad}  "
        f"({parts} parts, {docx_path.stat().st_size // 1024} KB)"
    )

    doc = Document(docx_path)
    heads = [p.text for p in doc.paragraphs if p.style.name.startswith("Heading")]
    print(f"  headings: {len(heads)}   tables: {len(doc.tables)}   paragraphs: {len(doc.paragraphs)}")

    # --- overflow: measured per RUN, since a paragraph can mix code and prose
    worst = []
    for p in all_paragraphs(doc):
        for r in p.runs:
            if r.font.name != "Consolas":
                continue
            size = r.font.size.pt if r.font.size else 10.5
            width = len(r.text) * size * 0.55
            if width > USABLE_PT - 8:
                worst.append((len(r.text), size, round(width, 1), r.text[:70]))
    if worst:
        print(f"  OVERFLOW: {len(worst)} run(s) wider than the column")
        for w in sorted(worst, reverse=True)[:10]:
            print(f"    {w[0]} chars @ {w[1]}pt = {w[2]}pt  {w[3]!r}")
    else:
        print("  code overflow: none")

    # --- content coverage
    doc_text = norm("\n".join(p.text for p in all_paragraphs(doc)))

    missing = []
    for tok in re.findall(r"`([^`\n]{3,80})`", md):
        t = norm(tok)
        if not t or "|" in t:
            continue  # a code span that straddles table cells
        if t not in doc_text:
            missing.append(tok)
    print(
        f"  inline tokens: {'all present' if not missing else str(len(missing)) + ' MISSING'}"
    )
    for m in missing[:15]:
        print(f"    {m!r}")

    cb_missing = []
    for body in code_blocks(md):
        for line in body.split("\n"):
            line = line.strip()
            if len(line) < 8:
                continue
            if norm(line) not in doc_text:
                cb_missing.append(line)
    print(f"  code lines: {'all present' if not cb_missing else str(len(cb_missing)) + ' MISSING'}")
    for m in cb_missing[:15]:
        print(f"    {m!r}")

    # --- cover
    if doc.tables:
        cover = doc.tables[0]
        print(f"  cover band: {cover.cell(0, 0).text!r}")
    if len(doc.tables) > 1:
        print("  cover facts:")
        for row in doc.tables[1].rows:
            print(f"    {row.cells[0].text} :: {row.cells[1].text[:72]}")
    print()


if __name__ == "__main__":
    for name in (sys.argv[1:] or ["FROM-ZERO.md", "COMMAND-SHEET.md"]):
        check(name)
