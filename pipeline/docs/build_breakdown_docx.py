"""Turn BREAKDOWN.md into a Word document in the Octopus runbook skin.

The Markdown file is the source of truth. Edit it, re-run this script, and the
Word document follows. Never edit the .docx directly.

    python pipeline/docs/build_breakdown_docx.py
    python pipeline/docs/build_breakdown_docx.py IN.md OUT.docx

The skin follows the house runbook used for customer delivery:

  * A4, 1 inch margins
  * a title block, then the statement of confidentiality
  * a document amendment history table
  * numbered Heading 1 / 2 / 3 so the navigation pane carries the outline
  * commands in Consolas on a light grey paragraph
  * tables in Table Grid, header row shaded and repeated on every page

It reuses the Markdown parser from build_docx.py, so the two scripts accept the
same Markdown.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from build_docx import parse_blocks  # noqa: E402  (the shared Markdown parser)

DEFAULT_SRC = HERE / "BREAKDOWN.md"
DEFAULT_OUT = HERE / "BREAKDOWN.docx"

# ---------------------------------------------------------------- palette ---
BODY_FONT = "Times New Roman"
CODE_FONT = "Consolas"
NAVY = RGBColor(0x1F, 0x38, 0x64)
H1_BLUE = RGBColor(0x2F, 0x54, 0x96)
H3_BLUE = RGBColor(0x1F, 0x37, 0x63)
GREY = RGBColor(0x60, 0x6B, 0x7A)

HEX_CODE_BG = "E7E6E6"
HEX_TABLE_HEAD = "DEEAF6"
HEX_GRID = "8EA9DB"


# ---------------------------------------------------------------- helpers ---
def _shade(element, fill: str) -> None:
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    element.append(shd)


def _cell_shade(cell, fill: str) -> None:
    _shade(cell._tc.get_or_add_tcPr(), fill)


def _repeat_header(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    hdr = OxmlElement("w:tblHeader")
    hdr.set(qn("w:val"), "true")
    trPr.append(hdr)


def _borders(table, color: str = HEX_GRID, sz: int = 4) -> None:
    tblPr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), str(sz))
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), color)
        borders.append(el)
    tblPr.append(borders)


def _spacing(par, before: float = 0, after: float = 6, line: float = 1.0) -> None:
    pf = par.paragraph_format
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.line_spacing = line


def _page_number_footer(section, label: str) -> None:
    par = section.footer.paragraphs[0]
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    par.text = ""
    run = par.add_run(f"{label}    |    page ")
    run.font.size = Pt(8)
    run.font.color.rgb = GREY
    run.font.name = BODY_FONT
    _field(par, "PAGE")
    run2 = par.add_run(" of ")
    run2.font.size = Pt(8)
    run2.font.color.rgb = GREY
    run2.font.name = BODY_FONT
    _field(par, "NUMPAGES")


def _field(par, name: str) -> None:
    run = par.add_run()
    run.font.size = Pt(8)
    run.font.color.rgb = GREY
    run.font.name = BODY_FONT
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {name} "
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.append(begin)
    run._r.append(instr)
    run._r.append(end)


# ----------------------------------------------------------------- styles ---
def setup_document(doc: Document) -> None:
    for section in doc.sections:
        section.page_width = Inches(8.27)
        section.page_height = Inches(11.69)
        section.left_margin = Inches(1)
        section.right_margin = Inches(1)
        section.top_margin = Inches(1)
        section.bottom_margin = Inches(1)

    normal = doc.styles["Normal"]
    normal.font.name = BODY_FONT
    normal.font.size = Pt(10.5)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.12

    for name, size, color in (
        ("Heading 1", 16, H1_BLUE),
        ("Heading 2", 13, H1_BLUE),
        ("Heading 3", 12, H3_BLUE),
    ):
        st = doc.styles[name]
        st.font.name = BODY_FONT
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.color.rgb = color
        st.paragraph_format.space_before = Pt(14 if name == "Heading 1" else 10)
        st.paragraph_format.space_after = Pt(6)
        st.paragraph_format.keep_with_next = True

    _page_number_footer(doc.sections[0], "HKU Ubuntu Intranet — Milestone Breakdown")


# ------------------------------------------------------------ inline text ---
def parse_inline(par, text: str, size: float = 10.5, bold_all: bool = False) -> None:
    """Render **bold** and `code` inside a paragraph."""
    for chunk in re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text):
        if not chunk:
            continue
        if chunk.startswith("**") and chunk.endswith("**"):
            run = par.add_run(chunk[2:-2])
            run.bold = True
        elif chunk.startswith("`") and chunk.endswith("`"):
            run = par.add_run(chunk[1:-1])
            run.font.name = CODE_FONT
            run.font.size = Pt(size - 0.5)
        else:
            run = par.add_run(chunk)
        if run.font.name is None:
            run.font.name = BODY_FONT
        if run.font.size is None:
            run.font.size = Pt(size)
        if bold_all:
            run.bold = True


# -------------------------------------------------------------- front page ---
def front_matter(md: str) -> dict:
    meta: dict[str, list[str]] = {}
    for key, value in re.findall(r"<!--\s*([a-z-]+):\s*(.*?)\s*-->", md):
        meta.setdefault(key, []).append(value)
    return meta


def add_title_block(doc: Document, meta: dict) -> None:
    titles = meta.get("title", [])
    if titles:
        par = doc.add_paragraph()
        _spacing(par, before=0, after=2)
        run = par.add_run(titles[0])
        run.font.size = Pt(18)
        run.font.bold = True
        run.font.color.rgb = NAVY
        run.font.name = BODY_FONT
    for line in meta.get("subtitle", []):
        par = doc.add_paragraph()
        _spacing(par, after=2)
        run = par.add_run(line)
        run.font.size = Pt(11.5)
        run.font.color.rgb = H1_BLUE
        run.font.name = BODY_FONT
    for line in meta.get("meta", []):
        par = doc.add_paragraph()
        _spacing(par, after=2)
        run = par.add_run(line)
        run.font.size = Pt(9.5)
        run.font.color.rgb = GREY
        run.font.name = BODY_FONT
    par = doc.add_paragraph()
    _spacing(par, after=10)


# ---------------------------------------------------------------- renderer ---
def render(doc: Document, blocks) -> None:
    center_next = False

    for block in blocks:
        kind = block[0]

        if kind == "code":
            _, _, body = block
            par = doc.add_paragraph()
            _spacing(par, before=4, after=8, line=1.0)
            _shade(par._p.get_or_add_pPr(), HEX_CODE_BG)
            lines = body.split("\n")
            for i, line in enumerate(lines):
                if i:
                    par.add_run().add_break()
                run = par.add_run(line)
                run.font.name = CODE_FONT
                run.font.size = Pt(9.5)
                run.font.color.rgb = RGBColor(0, 0, 0)
            continue

        if kind == "heading":
            _, level, text = block
            level = min(level, 3)
            par = doc.add_heading("", level=level)
            parse_inline(par, text, size={1: 16, 2: 13, 3: 12}[level], bold_all=True)
            for run in par.runs:
                run.font.color.rgb = H1_BLUE if level < 3 else H3_BLUE
                run.font.name = BODY_FONT
            continue

        if kind == "table":
            _, header, rows, _align = block
            table = doc.add_table(rows=1, cols=len(header))
            table.style = "Table Grid"
            table.alignment = WD_TABLE_ALIGNMENT.CENTER
            _borders(table)
            for i, text in enumerate(header):
                cell = table.rows[0].cells[i]
                cell.text = ""
                par = cell.paragraphs[0]
                _spacing(par, before=2, after=2, line=1.0)
                parse_inline(par, text, size=9.5, bold_all=True)
                _cell_shade(cell, HEX_TABLE_HEAD)
            _repeat_header(table.rows[0])
            for row_values in rows:
                cells = table.add_row().cells
                for i, text in enumerate(row_values):
                    if i >= len(cells):
                        break
                    cell = cells[i]
                    cell.text = ""
                    par = cell.paragraphs[0]
                    _spacing(par, before=2, after=2, line=1.0)
                    parse_inline(par, text, size=9.5)
            doc.add_paragraph().paragraph_format.space_after = Pt(2)
            continue

        if kind == "list":
            _, items = block
            for indent, marker, text in items:
                par = doc.add_paragraph(style="List Paragraph")
                _spacing(par, before=0, after=3, line=1.1)
                par.paragraph_format.left_indent = Inches(0.3 + 0.22 * (indent // 2))
                bullet = "•" if marker in ("-", "*", "+") else marker
                run = par.add_run(f"{bullet}  ")
                run.font.name = BODY_FONT
                run.font.size = Pt(10.5)
                parse_inline(par, text)
            continue

        if kind == "quote":
            for sub in block[1]:
                if sub[0] == "para":
                    par = doc.add_paragraph()
                    _spacing(par, before=2, after=8)
                    par.paragraph_format.left_indent = Inches(0.25)
                    parse_inline(par, sub[1])
                    _shade(par._p.get_or_add_pPr(), "FFF4E5")
            continue

        if kind == "para":
            _, text = block
            if text.strip() == "@@CENTER@@":
                center_next = True
                continue
            par = doc.add_paragraph()
            _spacing(par, before=0, after=6)
            if center_next:
                par.alignment = WD_ALIGN_PARAGRAPH.CENTER
                center_next = False
            parse_inline(par, text)
            continue

        if kind == "hr":
            par = doc.add_paragraph()
            _spacing(par, before=4, after=8)
            pPr = par._p.get_or_add_pPr()
            borders = OxmlElement("w:pBdr")
            bottom = OxmlElement("w:bottom")
            bottom.set(qn("w:val"), "single")
            bottom.set(qn("w:sz"), "6")
            bottom.set(qn("w:space"), "1")
            bottom.set(qn("w:color"), HEX_GRID)
            borders.append(bottom)
            pPr.append(borders)
            continue


def build(src: Path, out: Path) -> None:
    md = src.read_text(encoding="utf-8")

    # strip the front-matter markers; keep the "center" directive as a sentinel
    md = re.sub(r"<!--\s*[a-z-]+:.*?-->", "", md)
    md = re.sub(r"<!--\s*center\s*-->", "\n@@CENTER@@\n", md)

    doc = Document()
    setup_document(doc)
    meta = front_matter(src.read_text(encoding="utf-8"))
    add_title_block(doc, meta)

    blocks = parse_blocks(md.splitlines())
    render(doc, blocks)

    doc.core_properties.title = (meta.get("title") or ["BREAKDOWN"])[0]
    doc.core_properties.subject = " | ".join(meta.get("meta", []))
    doc.core_properties.author = "Rainbow Tech Information (HK) Ltd."
    doc.core_properties.category = "Configuration Runbook"

    doc.save(out)
    print(f"wrote {out}")


if __name__ == "__main__":
    if len(sys.argv) >= 3:
        build(Path(sys.argv[1]), Path(sys.argv[2]))
    else:
        build(DEFAULT_SRC, DEFAULT_OUT)
