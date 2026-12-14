"""Turn a Markdown file into a Word document.

The Markdown file is the source of truth. Edit it, re-run this script, and
the Word document follows. Never edit the .docx directly.

    python pipeline/docs/build_docx.py                       # FROM-ZERO.md -> FROM-ZERO.docx
    python pipeline/docs/build_docx.py COMMAND-SHEET.md       # -> COMMAND-SHEET.docx
    python pipeline/docs/build_docx.py IN.md OUT.docx         # explicit names

The source may carry cover metadata as HTML comments, which are stripped
before parsing:

    <!-- cover-title: Command Sheet -->
    <!-- cover-subtitle: One line under the title -->
    <!-- cover-meta: Hosts | 192.168.147.110 / .111 / .112 -->

Without those markers a sensible default cover is generated from the file name.

What it does:
  * cover page — title, subtitle and a facts table
  * a static contents list built from the level-2 headings
  * headings that carry Word's own heading styles, so the document has a
    navigation pane and a real outline
  * GFM tables -> Word tables, header row shaded and repeated on every page
  * fenced code -> a shaded, bordered box in a monospace face
  * inline `code` -> shaded monospace runs
  * blockquotes -> an amber callout with a coloured left rule
  * a footer with the page number
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

HERE = Path(__file__).parent
DEFAULT_SRC = HERE / "FROM-ZERO.md"
DEFAULT_OUT = HERE / "FROM-ZERO.docx"

# ---------------------------------------------------------------- palette ---
NAVY = RGBColor(0x1F, 0x38, 0x64)
BLUE = RGBColor(0x2E, 0x5C, 0x8A)
SLATE = RGBColor(0x33, 0x3F, 0x4E)
GREY = RGBColor(0x60, 0x6B, 0x7A)
RED = RGBColor(0xA3, 0x2A, 0x2A)
GREEN = RGBColor(0x1E, 0x6B, 0x45)

HEX_NAVY = "1F3864"
HEX_BLUE = "2E5C8A"
HEX_CODE_BG = "F4F5F7"
HEX_CODE_BORDER = "D0D5DD"
HEX_INLINE_BG = "EDF1F5"
HEX_QUOTE_BG = "FFF8E6"
HEX_QUOTE_BAR = "D9A441"
HEX_ROW_ALT = "F7F9FB"
HEX_HEADER_BG = "1F3864"
HEX_GRID = "C9D1DA"

BODY_FONT = "Calibri"
CODE_FONT = "Consolas"

USABLE_CM = 16.6  # A4 minus 2.2cm margins

# The `<!-- center -->` marker becomes a paragraph of its own, and the
# paragraph after it is centred.
CENTER_SENTINEL = "@@CENTER@@"


# ------------------------------------------------------------- xml helpers ---
def _shade(element, fill: str) -> None:
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    element.append(shd)


def shade_paragraph(par, fill: str) -> None:
    _shade(par._p.get_or_add_pPr(), fill)


def shade_run(run, fill: str) -> None:
    _shade(run._r.get_or_add_rPr(), fill)


def _border(parent, edge: str, sz: int, color: str, space: int = 0) -> None:
    el = OxmlElement(f"w:{edge}")
    el.set(qn("w:val"), "single")
    el.set(qn("w:sz"), str(sz))
    el.set(qn("w:space"), str(space))
    el.set(qn("w:color"), color)
    parent.append(el)


def paragraph_borders(par, **edges) -> None:
    """edges: top/bottom/left/right -> (sz, color)"""
    pPr = par._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    for edge in ("top", "left", "bottom", "right"):
        if edge in edges:
            sz, color = edges[edge]
            _border(pBdr, edge, sz, color, space=6 if edge == "left" else 2)
    pPr.append(pBdr)


def cell_shade(cell, fill: str) -> None:
    _shade(cell._tc.get_or_add_tcPr(), fill)


def cell_margins(cell, top=60, start=90, bottom=60, end=90) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    mar = OxmlElement("w:tcMar")
    for name, val in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        el = OxmlElement(f"w:{name}")
        el.set(qn("w:w"), str(val))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tcPr.append(mar)


def table_borders(table, color: str = HEX_GRID, sz: int = 4) -> None:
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


def repeat_header(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    trPr.append(el)


def keep_with_next(par) -> None:
    pPr = par._p.get_or_add_pPr()
    el = OxmlElement("w:keepNext")
    pPr.append(el)


def page_number_footer(section, label: str) -> None:
    footer = section.footer
    par = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    par.paragraph_format.space_before = Pt(4)

    run = par.add_run(label + "     |     ")
    run.font.size = Pt(8)
    run.font.color.rgb = GREY
    run.font.name = BODY_FONT

    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    inner_r = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")
    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), "16")
    rPr.append(sz)
    inner_r.append(rPr)
    t = OxmlElement("w:t")
    t.text = "1"
    inner_r.append(t)
    fld.append(inner_r)
    par._p.append(fld)

    tail = par.add_run("  of  ")
    tail.font.size = Pt(8)
    tail.font.color.rgb = GREY

    fld2 = OxmlElement("w:fldSimple")
    fld2.set(qn("w:instr"), "NUMPAGES")
    inner_r2 = OxmlElement("w:r")
    t2 = OxmlElement("w:t")
    t2.text = "1"
    inner_r2.append(t2)
    fld2.append(inner_r2)
    par._p.append(fld2)


# ------------------------------------------------------------- md parsing ---
INLINE_RE = re.compile(
    r"(`[^`]+`|\*\*[^*]+\*\*|__[^_]+__|\*[^*\n]+\*|\[[^\]]+\]\([^)]+\))"
)


def parse_inline(par, text: str, base_size: float = 10.5, base_color=None) -> None:
    """Render markdown inline markup into runs on `par`.

    base_size=None leaves the run size to the paragraph style — that is what
    the heading renderer wants.
    """

    def _size(run):
        if base_size is not None:
            run.font.size = Pt(base_size)

    for part in INLINE_RE.split(text):
        if not part:
            continue
        if part.startswith("`") and part.endswith("`") and len(part) > 2:
            run = par.add_run(part[1:-1])
            run.font.name = CODE_FONT
            if base_size is not None:
                run.font.size = Pt(base_size - 1.0)
            run.font.color.rgb = RGBColor(0x1A, 0x35, 0x5E)
            shade_run(run, HEX_INLINE_BG)
        elif (part.startswith("**") and part.endswith("**")) or (
            part.startswith("__") and part.endswith("__")
        ):
            run = par.add_run(part[2:-2])
            run.bold = True
            run.font.name = BODY_FONT
            _size(run)
            if base_color is not None:
                run.font.color.rgb = base_color
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            run = par.add_run(part[1:-1])
            run.italic = True
            run.font.name = BODY_FONT
            _size(run)
        elif part.startswith("[") and "](" in part:
            label, _, url = part[1:-1].partition("](")
            url = url.rstrip(")")
            run = par.add_run(label)
            run.font.name = BODY_FONT
            _size(run)
            run.font.color.rgb = BLUE
            run.underline = True
        else:
            run = par.add_run(part)
            run.font.name = BODY_FONT
            _size(run)
            if base_color is not None:
                run.font.color.rgb = base_color


def parse_blocks(lines):
    """Turn markdown lines into a list of block tuples."""
    blocks = []
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        if not line.strip():
            i += 1
            continue

        # fenced code
        if line.lstrip().startswith("```"):
            lang = line.lstrip()[3:].strip()
            i += 1
            buf = []
            while i < n and not lines[i].lstrip().startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1  # closing fence
            blocks.append(("code", lang, "\n".join(buf)))
            continue

        # blockquote
        if line.lstrip().startswith(">"):
            buf = []
            while i < n and lines[i].lstrip().startswith(">"):
                buf.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            blocks.append(("quote", parse_blocks(buf)))
            continue

        # heading
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            blocks.append(("heading", len(m.group(1)), m.group(2).strip()))
            i += 1
            continue

        # horizontal rule
        if re.match(r"^\s*([-*_])(\s*\1){2,}\s*$", line):
            blocks.append(("hr",))
            i += 1
            continue

        # table
        if "|" in line and i + 1 < n and re.match(
            r"^\s*\|?[\s:|-]*-[\s:|-]*\|?\s*$", lines[i + 1]
        ) and "|" in lines[i + 1]:
            header = [c.strip() for c in line.strip().strip("|").split("|")]
            align = []
            for spec in lines[i + 1].strip().strip("|").split("|"):
                spec = spec.strip()
                if spec.startswith(":") and spec.endswith(":"):
                    align.append("center")
                elif spec.endswith(":"):
                    align.append("right")
                else:
                    align.append("left")
            i += 2
            rows = []
            while i < n and lines[i].strip() and "|" in lines[i]:
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            blocks.append(("table", header, rows, align))
            continue

        # list
        if re.match(r"^\s*([-*+]|\d+[.)])\s+", line):
            items = []
            while i < n and re.match(r"^\s*([-*+]|\d+[.)])\s+", lines[i]):
                m = re.match(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$", lines[i])
                indent = len(m.group(1))
                text = m.group(3).strip()
                i += 1
                while (
                    i < n
                    and lines[i].strip()
                    and not re.match(r"^\s*([-*+]|\d+[.)])\s+", lines[i])
                    and not lines[i].lstrip().startswith("```")
                    and (len(lines[i]) - len(lines[i].lstrip())) > indent
                ):
                    text += " " + lines[i].strip()
                    i += 1
                items.append((indent, m.group(2), text))
            blocks.append(("list", items))
            continue

        # paragraph
        buf = [line.strip()]
        i += 1
        while i < n and lines[i].strip():
            nxt = lines[i]
            if nxt.lstrip().startswith(("```", ">", "#")):
                break
            if re.match(r"^\s*([-*+]|\d+[.)])\s+", nxt):
                break
            if "|" in nxt and i + 1 < n and re.match(
                r"^\s*\|?[\s:|-]*-[\s:|-]*\|?\s*$", lines[i + 1]
            ):
                break
            buf.append(nxt.strip())
            i += 1
        blocks.append(("para", " ".join(buf)))
    return blocks


# --------------------------------------------------------------- rendering ---
class Builder:
    def __init__(self, doc: Document):
        self.doc = doc
        self.quote_depth = 0
        self.center_next = False

    # -- headings
    def heading(self, level: int, text: str) -> None:
        if level == 1:
            par = self.doc.add_heading("", level=1)
        elif level == 2:
            par = self.doc.add_heading("", level=2)
        else:
            par = self.doc.add_heading("", level=3)
        parse_inline(par, text, base_size=None if level < 3 else 12.0)
        for run in par.runs:
            if run.font.size is None:
                run.font.name = BODY_FONT
        if level == 2:
            paragraph_borders(par, bottom=(8, HEX_NAVY))
            keep_with_next(par)
        elif level >= 3:
            keep_with_next(par)

    # -- paragraph
    def para(self, text: str, indent: float = 0.0, color=None) -> None:
        # the "<!-- center -->" marker arrives as a sentinel paragraph; it
        # centres the paragraph that comes after it and prints nothing.
        if text.strip() == CENTER_SENTINEL:
            self.center_next = True
            return None
        par = self.doc.add_paragraph()
        parse_inline(par, text, base_color=color)
        if indent:
            par.paragraph_format.left_indent = Cm(indent)
        if self.center_next:
            par.alignment = WD_ALIGN_PARAGRAPH.CENTER
            self.center_next = False
        if self.quote_depth:
            shade_paragraph(par, HEX_QUOTE_BG)
            paragraph_borders(par, left=(18, HEX_QUOTE_BAR))
        return par

    # -- list
    def bullet(self, items, base_indent: float = 0.0) -> None:
        for indent, marker, text in items:
            ordered = bool(re.match(r"^\d", marker))
            level = min(3, indent // 2)
            par = self.doc.add_paragraph(style="List Number" if ordered else "List Bullet")
            parse_inline(par, text)
            par.paragraph_format.left_indent = Cm(base_indent + 0.4 + level * 0.55)
            par.paragraph_format.space_after = Pt(2)
            par.paragraph_format.space_before = Pt(0)
            if self.quote_depth:
                shade_paragraph(par, HEX_QUOTE_BG)
                paragraph_borders(par, left=(18, HEX_QUOTE_BAR))

    # -- code block
    def code(self, lang: str, body: str) -> None:
        if self.quote_depth:
            # inside a callout a code block is a run of shaded paragraphs, so
            # the callout's left rule stays unbroken
            for raw in body.split("\n"):
                par = self.doc.add_paragraph()
                run = par.add_run(raw if raw.strip() else " ")
                run.font.name = CODE_FONT
                run.font.size = Pt(8.5)
                run.font.color.rgb = RGBColor(0x1A, 0x1A, 0x1A)
                par.paragraph_format.space_before = Pt(0)
                par.paragraph_format.space_after = Pt(0)
                par.paragraph_format.line_spacing = 1.0
                par.paragraph_format.left_indent = Cm(0.4)
                shade_paragraph(par, HEX_QUOTE_BG)
                paragraph_borders(par, left=(18, HEX_QUOTE_BAR))
            self._spacer()
            return

        table = self.doc.add_table(rows=1, cols=1)
        table.alignment = WD_TABLE_ALIGNMENT.LEFT
        table.autofit = True
        table_borders(table, HEX_CODE_BORDER, 4)
        cell = table.cell(0, 0)
        cell_shade(cell, HEX_CODE_BG)
        cell_margins(cell, 90, 120, 90, 120)
        cell.text = ""

        # Size the face to the block so the widest line fits the measure and
        # does not wrap. Consolas advances 0.55em; the text column is
        # USABLE_CM minus the cell's left and right margins.
        text_pt = (USABLE_CM - 0.42) / 2.54 * 72.0
        widest = max((len(l) for l in body.split("\n")), default=1)
        size = min(8.5, max(7.0, text_pt / max(widest, 1) / 0.55))

        first = True
        for raw in body.split("\n"):
            par = cell.paragraphs[0] if first else cell.add_paragraph()
            first = False
            run = par.add_run(raw if raw.strip() else " ")
            run.font.name = CODE_FONT
            run.font.size = Pt(round(size, 1))
            run.font.color.rgb = RGBColor(0x1A, 0x1A, 0x1A)
            par.paragraph_format.space_before = Pt(0)
            par.paragraph_format.space_after = Pt(0)
            par.paragraph_format.line_spacing = 1.0

        self._spacer()

    # -- table
    def table(self, header, rows, align) -> None:
        cols = len(header)
        table = self.doc.add_table(rows=1, cols=cols)
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.LEFT
        table.autofit = True
        table_borders(table)

        hdr = table.rows[0]
        repeat_header(hdr)
        for idx, label in enumerate(header):
            cell = hdr.cells[idx]
            cell_shade(cell, HEX_HEADER_BG)
            cell_margins(cell)
            par = cell.paragraphs[0]
            par.paragraph_format.space_before = Pt(1)
            par.paragraph_format.space_after = Pt(1)
            run = par.add_run(label)
            run.bold = True
            run.font.size = Pt(9.0)
            run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            run.font.name = BODY_FONT

        for r_idx, row in enumerate(rows):
            cells = table.add_row().cells
            for c_idx in range(cols):
                text = row[c_idx] if c_idx < len(row) else ""
                cell = cells[c_idx]
                if r_idx % 2 == 1:
                    cell_shade(cell, HEX_ROW_ALT)
                cell_margins(cell)
                par = cell.paragraphs[0]
                par.paragraph_format.space_before = Pt(1)
                par.paragraph_format.space_after = Pt(1)
                if align and c_idx < len(align) and align[c_idx] == "center":
                    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
                parse_inline(par, text, base_size=9.0)

        self._spacer()

    # -- callout
    def quote(self, blocks) -> None:
        self.quote_depth += 1
        for block in blocks:
            self.render(block, in_quote=True)
        self.quote_depth -= 1
        self._spacer()

    def hr(self) -> None:
        par = self.doc.add_paragraph()
        par.paragraph_format.space_before = Pt(6)
        par.paragraph_format.space_after = Pt(8)
        paragraph_borders(par, bottom=(6, "D9DEE5"))

    def _spacer(self) -> None:
        par = self.doc.add_paragraph()
        par.paragraph_format.space_before = Pt(0)
        par.paragraph_format.space_after = Pt(0)
        for run in par.runs:
            run.font.size = Pt(4)

    # -- dispatch
    def render(self, block, in_quote: bool = False) -> None:
        kind = block[0]
        if kind == "heading":
            self.heading(block[1], block[2])
        elif kind == "para":
            self.para(block[1])
        elif kind == "list":
            self.bullet(block[1])
        elif kind == "code":
            self.code(block[1], block[2])
        elif kind == "table":
            self.table(block[1], block[2], block[3])
        elif kind == "hr":
            self.hr()
        elif kind == "quote":
            if not in_quote:
                self.quote(block[1])


# ------------------------------------------------------------------ styles ---
def setup_styles(doc: Document) -> None:
    normal = doc.styles["Normal"]
    normal.font.name = BODY_FONT
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = SLATE
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.12

    specs = {
        "Heading 1": (20, NAVY, 16, 8),
        "Heading 2": (15, NAVY, 16, 6),
        "Heading 3": (12.5, BLUE, 12, 4),
    }
    for name, (size, color, before, after) in specs.items():
        st = doc.styles[name]
        st.font.name = BODY_FONT
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.color.rgb = color
        st.font.italic = False
        st.paragraph_format.space_before = Pt(before)
        st.paragraph_format.space_after = Pt(after)
        st.paragraph_format.keep_with_next = True

    for name in ("List Bullet", "List Number"):
        st = doc.styles[name]
        st.font.name = BODY_FONT
        st.font.size = Pt(10.5)
        st.font.color.rgb = SLATE
        st.paragraph_format.space_after = Pt(2)


def setup_page(doc: Document) -> None:
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.left_margin = Cm(2.2)
    section.right_margin = Cm(2.2)
    section.top_margin = Cm(2.0)
    section.bottom_margin = Cm(2.0)
    page_number_footer(section, "HKU ENGG Intranet — From Zero to DEV / UAT / PROD")


def build_cover(
    doc: Document,
    meta_rows,
    title: str = "HKU ENGG Intranet",
    subtitle: str = "From Zero to DEV / UAT / PROD",
    tagline: str = (
        "Build guide for the independent lab — 192.168.147.110 (DEV + CI), "
        ".111 (UAT), .112 (PROD)"
    ),
    note: str = (
        "This is the **independent** lab. It shares nothing with the "
        "`.103` / `.104` / `.105` lab where the live site is being tested "
        "from outside — not a host, not a database, not a Jenkins job, not a "
        "registry, not an SSH key."
    ),
) -> None:
    band = doc.add_table(rows=1, cols=1)
    band.autofit = True
    cell = band.cell(0, 0)
    cell_shade(cell, HEX_NAVY)
    cell_margins(cell, 460, 200, 460, 200)
    cell.text = ""

    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    r = p.add_run(title)
    r.bold = True
    r.font.size = Pt(26)
    r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    r.font.name = BODY_FONT
    p.paragraph_format.space_after = Pt(4)

    p2 = cell.add_paragraph()
    r2 = p2.add_run(subtitle)
    r2.font.size = Pt(16)
    r2.font.color.rgb = RGBColor(0xC9, 0xD8, 0xEC)
    r2.font.name = BODY_FONT
    p2.paragraph_format.space_after = Pt(8)

    if tagline:
        p3 = cell.add_paragraph()
        r3 = p3.add_run(tagline)
        r3.font.size = Pt(10.5)
        r3.font.color.rgb = RGBColor(0xA9, 0xBC, 0xD6)
        r3.font.name = BODY_FONT
        p3.paragraph_format.space_after = Pt(0)

    doc.add_paragraph().paragraph_format.space_after = Pt(10)

    t = doc.add_table(rows=0, cols=2)
    t.autofit = True
    table_borders(t, HEX_GRID, 4)
    for k, v in meta_rows:
        cells = t.add_row().cells
        cells[0].width = Cm(4.6)
        cells[1].width = Cm(12.0)
        for c in cells:
            cell_margins(c, 70, 110, 70, 110)
        p = cells[0].paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(k)
        r.bold = True
        r.font.size = Pt(9.5)
        r.font.name = BODY_FONT
        r.font.color.rgb = NAVY
        cell_shade(cells[0], "EEF2F7")
        p = cells[1].paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        parse_inline(p, v, base_size=9.5)

    if note:
        doc.add_paragraph().paragraph_format.space_after = Pt(4)
        np = doc.add_paragraph()
        parse_inline(np, note, base_size=9.5, base_color=GREY)


def build_contents(doc: Document, headings) -> None:
    p = doc.add_heading("", level=1)
    r = p.add_run("Contents")
    r.font.name = BODY_FONT
    paragraph_borders(p, bottom=(12, HEX_NAVY))

    for num, text in headings:
        par = doc.add_paragraph()
        par.paragraph_format.space_after = Pt(3)
        par.paragraph_format.left_indent = Cm(0.2)
        r1 = par.add_run(f"{num}   ")
        r1.bold = True
        r1.font.size = Pt(10.5)
        r1.font.name = BODY_FONT
        r1.font.color.rgb = NAVY
        r2 = par.add_run(text)
        r2.font.size = Pt(10.5)
        r2.font.name = BODY_FONT
        r2.font.color.rgb = SLATE


def read_cover_meta(md: str):
    """Pull the cover metadata out of the `<!-- cover-... -->` markers.

    Recognised keys: title, subtitle, tagline, note.
    `cover-meta` carries a `key | value` pair and may appear many times.
    The markers are removed from the returned body so they never reach Word.
    """
    fields = {}
    rows = []

    body = md
    for key in ("title", "subtitle", "tagline", "note"):
        m = re.search(r"<!--\s*cover-%s:\s*(.*?)\s*-->" % key, body, re.S)
        if m:
            fields[key] = m.group(1).strip()

    def meta_row(m):
        parts = m.group(1).split("|", 1)
        rows.append((parts[0].strip(), parts[1].strip() if len(parts) > 1 else ""))

    body = re.sub(r"<!--\s*cover-meta:\s*(.*?)\s*-->", meta_row, body)
    body = re.sub(r"<!--\s*cover-[a-z-]+:.*?-->\s*", "", body, flags=re.S)

    # The `<!-- center -->` marker is not a cover marker: it stays in the
    # body and centres the paragraph that follows it. The blank lines around
    # the sentinel keep it a paragraph of its own — without them the marker
    # and the paragraph it centres would be joined into one.
    body = re.sub(r"<!--\s*center\s*-->", "\n\n%s\n\n" % CENTER_SENTINEL, body)

    return fields, rows, body


def main() -> int:
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_SRC
    if not src.is_absolute() and not src.exists():
        src = HERE / src
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else src.with_suffix(".docx")

    if not src.exists():
        print(f"ERROR: {src} not found", file=sys.stderr)
        return 1

    md = src.read_text(encoding="utf-8")
    fields, meta, body = read_cover_meta(md)
    blocks = parse_blocks(body.split("\n"))

    doc = Document()
    setup_styles(doc)
    setup_page(doc)

    title = fields.get("title") or src.stem.replace("-", " ").title()
    subtitle = fields.get("subtitle") or (
        "The Markdown file is the source of truth — edit it and re-run this script."
    )
    if not meta:
        meta = [
            ("Document", f"{src.name} (the source of truth) → {out.name}"),
            ("Date", "2026-12-07"),
        ]
    build_cover(
        doc,
        meta,
        title=title,
        subtitle=subtitle,
        tagline=fields.get("tagline", ""),
        note=fields.get("note", ""),
    )

    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    # the contents list is built from the level-2 headings in the source
    toc = []
    for b in blocks:
        if b[0] == "heading" and b[1] == 2:
            m = re.match(r"^(\d+(?:\.\d+)?)\.?\s+(.*)$", b[2])
            if m:
                toc.append((m.group(1), m.group(2)))
                continue
            m = re.match(r"^(Step\s+\d+)\s*[—–-]\s*(.*)$", b[2])
            if m:
                toc.append((m.group(1), m.group(2)))
                continue
            toc.append(("", b[2]))
    build_contents(doc, toc)

    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    builder = Builder(doc)
    started = False
    for block in blocks:
        # the level-1 heading is the title; the cover already carries it
        if block[0] == "heading" and block[1] == 1 and not started:
            started = True
            continue
        builder.render(block)

    doc.save(out)
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
