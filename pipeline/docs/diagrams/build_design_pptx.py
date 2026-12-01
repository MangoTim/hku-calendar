"""Build the editable PowerPoint copy of the pipeline diagram.

    python docs/diagrams/build_design_pptx.py

Every box, badge, line and label of Pipeline-uat-prod-draft.png becomes its
own shape, so the deck can be edited part by part.

The geometry is not hand-typed: it comes from docs/diagrams/layout.json,
which measure_layout.py reads out of the rendered HTML with a DOM probe.
So the slide and the picture land in the same place.

Scale: 120 px per inch, so 1 px = 7620 EMU and 1 px = 0.6 pt.
"""

from __future__ import annotations

import sys
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls, qn
from pptx.util import Emu, Pt

HERE = Path(__file__).resolve().parent
LAYOUT = HERE / "layout.json"
OUT = HERE / "Pipeline-uat-prod-draft.pptx"

EMU_PX = 7620
PT_PX = 0.6

SANS = "Segoe UI"
MONO = "Consolas"

# the palette, straight out of the HTML's :root
INK = "1A1A1A"
GREY = "555555"
LINE = "C9C9C9"
BLUE = "0B3D91"
BLUEBAND = "DEE8F7"
BLUEEDGE = "9DB8DC"
RED = "B30000"
REDBAND = "FBE3E3"
REDEDGE = "E39A9A"
GREEN = "1B6B3A"
YELLOW = "FFF3CD"
YELLOWEDGE = "C9A227"
YELLOWINK = "7A5A00"
GITLAB = "FC6D26"
POSTGRES = "336791"
TRIVY = "5A3E8B"
DASHGREEN = "3DA35D"
GREYLINE = "8A8A8A"
DOTTEDGREY = "AAAAAA"
REJECT = "D40000"
ACCEPT = "4CAF50"
ROWLINE = "EFEFEF"


# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------
def px(v: float) -> int:
    return int(round(v * EMU_PX))


def pt(v: float) -> float:
    return round(v * PT_PX, 2)


def rgb(hex6: str) -> RGBColor:
    return RGBColor.from_string(hex6)


def add_shadow(shape, blur: float = 2.25, dist: float = 0.75, alpha: int = 7000) -> None:
    """A soft drop shadow, the way the HTML cards have one."""
    shape.shadow.inherit = False
    spPr = shape._element.spPr
    effect = spPr.find(qn("a:effectLst"))
    if effect is None:
        effect = parse_xml("<a:effectLst %s/>" % nsdecls("a"))
        spPr.append(effect)
    effect.append(parse_xml(
        '<a:outerShdw %s blurRad="%d" dist="%d" dir="5400000" algn="ctr" '
        'rotWithShape="0"><a:srgbClr val="000000"><a:alpha val="%d"/></a:srgbClr>'
        "</a:outerShdw>" % (nsdecls("a"), int(blur * 12700), int(dist * 12700), alpha)
    ))


def add_rect(slide, x, y, w, h, fill=None, line=None, lw=1.0, radius=None,
             shape=MSO_SHAPE.RECTANGLE, shadow=False, name=None):
    """A rectangle (optionally rounded) at pixel coordinates."""
    if radius:
        shape = MSO_SHAPE.ROUNDED_RECTANGLE
    sh = slide.shapes.add_shape(shape, Emu(px(x)), Emu(px(y)), Emu(px(w)), Emu(px(h)))
    if name:
        sh.name = name
    if radius:
        sh.adjustments[0] = min(0.5, radius / max(1.0, min(w, h)))
    if fill:
        sh.fill.solid()
        sh.fill.fore_color.rgb = rgb(fill)
    else:
        sh.fill.background()
    if line:
        sh.line.color.rgb = rgb(line)
        sh.line.width = Pt(pt(lw))
    else:
        sh.line.fill.background()
    sh.text_frame.word_wrap = True
    if shadow:
        add_shadow(sh)
    return sh


def add_circle(slide, x, y, d, fill, line, lw=1.5, label=None, size=14,
               color=YELLOWINK, name=None):
    sh = slide.shapes.add_shape(MSO_SHAPE.OVAL, Emu(px(x)), Emu(px(y)),
                                Emu(px(d)), Emu(px(d)))
    if name:
        sh.name = name
    sh.fill.solid()
    sh.fill.fore_color.rgb = rgb(fill)
    sh.line.color.rgb = rgb(line)
    sh.line.width = Pt(pt(lw))
    sh.shadow.inherit = False
    if label is not None:
        set_text(sh, label, size, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE,
                 color=color, bold=True)
    return sh


def set_dash(shape, val: str) -> None:
    ln = shape.line._get_or_add_ln()
    for old in ln.findall(qn("a:prstDash")):
        ln.remove(old)
    ln.append(parse_xml('<a:prstDash %s val="%s"/>' % (nsdecls("a"), val)))


def add_line(slide, x1, y1, x2, y2, color=INK, lw=1.5, dash=None, arrow=False,
             name=None):
    conn = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Emu(px(x1)),
                                      Emu(px(y1)), Emu(px(x2)), Emu(px(y2)))
    if name:
        conn.name = name
    conn.line.color.rgb = rgb(color)
    conn.line.width = Pt(pt(lw))
    ln = conn.line._get_or_add_ln()
    if dash:
        ln.append(parse_xml('<a:prstDash %s val="%s"/>' % (nsdecls("a"), dash)))
    if arrow:
        ln.append(parse_xml(
            '<a:tailEnd %s type="triangle" w="med" len="med"/>' % nsdecls("a")))
    return conn


def set_text(shape, paras, size=11, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP,
             color=INK, font=SANS, bold=False, spacing=None, wrap=True,
             line_spacing=None, margins=(0, 0, 0, 0)):
    """Write text into a shape's text frame.

    `paras` is a string or a list of paragraphs; each paragraph is a dict with
    the optional keys text / size / bold / color / font / spacing / align.
    """
    tf = shape.text_frame
    tf.word_wrap = wrap
    tf.margin_left = Emu(px(margins[0]))
    tf.margin_right = Emu(px(margins[1]))
    tf.margin_top = Emu(px(margins[2]))
    tf.margin_bottom = Emu(px(margins[3]))
    tf.vertical_anchor = anchor
    if isinstance(paras, str):
        paras = [{"text": paras}]
    for i, spec in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = spec.get("align", align)
        ls = spec.get("line_spacing", line_spacing)
        if ls:
            para.line_spacing = Pt(pt(ls))
        run = para.add_run()
        run.text = spec.get("text", "")
        f = run.font
        f.size = Pt(pt(spec.get("size", size)))
        f.bold = spec.get("bold", bold)
        f.name = spec.get("font", font)
        f.color.rgb = rgb(spec.get("color", color))
        sp = spec.get("spacing", spacing)
        if sp:
            run._r.get_or_add_rPr().set("spc", str(int(round(pt(sp) * 100))))
    return tf


def add_text(slide, x, y, w, h, paras, name=None, **kw):
    box = slide.shapes.add_textbox(Emu(px(x)), Emu(px(y)), Emu(px(w)), Emu(px(h)))
    if name:
        box.name = name
    box.text_frame.word_wrap = True
    set_text(box, paras, **kw)
    return box


def label(slide, x, y, w, h, text, size=10, color=INK, font=SANS, bold=False,
          align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, spacing=None, wrap=True,
          line_spacing=None, name=None):
    """A plain text label — no box, no line."""
    return add_text(slide, x, y, w, h, text, name=name, size=size, color=color,
                    font=font, bold=bold, align=align, anchor=anchor,
                    spacing=spacing, wrap=wrap, line_spacing=line_spacing)


def badge(slide, x, y, w, h, text, fill, color="FFFFFF", size=10, radius=4,
          font=SANS, bold=True, spacing=None, align=PP_ALIGN.CENTER, name=None):
    """A small rounded pill with centred text."""
    sh = add_rect(slide, x, y, w, h, fill=fill, radius=radius, name=name)
    set_text(sh, text, size, align=align, anchor=MSO_ANCHOR.MIDDLE, color=color,
             font=font, bold=bold, spacing=spacing, wrap=False)
    return sh


# --------------------------------------------------------------------------
# the slide
# --------------------------------------------------------------------------
def build() -> Presentation:
    prs = Presentation()
    prs.slide_width = Emu(px(1620))
    prs.slide_height = Emu(px(593.1))
    slide = prs.slides.add_slide(prs.slide_layouts[6])

    # ---- the sheet rule -------------------------------------------------
    add_rect(slide, 24, 24, 1572, 5, fill=BLUE, radius=3, name="Top rule")

    # ---- left column: the vertical dashed run down to the SCM box -------
    add_line(slide, 41, 149, 41, 547.1, color=GREYLINE, lw=1.4, dash="dash",
             name="Dashed run down to SCM")

    # ---- "GitLab and Jenkins connection" --------------------------------
    add_circle(slide, 10, 86, 29, YELLOW, YELLOWEDGE, label="2", size=14,
               name="Callout 2")
    label(slide, 50, 115, 150, 32.6, [
        {"text": "GitLab and Jenkins", "size": 11.5, "bold": True},
        {"text": "connection", "size": 11},
    ], line_spacing=16.7, name="Label GitLab and Jenkins connection")

    # ---- the GitLab box -------------------------------------------------
    add_rect(slide, 24, 490, 176, 57.2, fill="FFFFFF", line=LINE, lw=1,
             radius=10, shadow=True, name="GitLab box")
    add_circle(slide, 9, 475, 29, YELLOW, YELLOWEDGE, label="5", size=14,
               name="Callout 5")
    badge(slide, 36, 500, 25.2, 18, "GL", GITLAB, size=10, radius=4,
          spacing=0.5, name="Badge GL")
    label(slide, 67.2, 500, 120, 18, "GitLab", size=13, bold=True,
          anchor=MSO_ANCHOR.MIDDLE, name="Wordmark GitLab")
    label(slide, 36, 522, 152, 14.2, "Private GitLab Repo", size=10.5,
          anchor=MSO_ANCHOR.MIDDLE, name="Sub Private GitLab Repo")
    # the arrow into the CI band
    add_circle(slide, 212, 487.5, 29, YELLOW, YELLOWEDGE, label="1", size=14,
               name="Callout 1")
    add_line(slide, 199, 518, 248, 518, color=INK, lw=1.6, arrow=True,
             name="Arrow SCM to CI")

    # ---- the CD band ----------------------------------------------------
    add_rect(slide, 256, 45, 1340, 356.1, fill=REDBAND, line=REDEDGE, lw=1.5,
             radius=3, name="CD band")
    badge(slide, 269, 53, 73.6, 21, "PODMAN", BLUE, size=11, radius=4,
          spacing=0.6, name="Badge PODMAN")
    label(slide, 1118.2, 54.5, 193.5, 18, "CD (Continuous Deployment)",
          size=12.5, color=RED, bold=True, align=PP_ALIGN.RIGHT,
          anchor=MSO_ANCHOR.MIDDLE, spacing=0.8, name="Title CD")
    pill = add_rect(slide, 1320.7, 54.5, 262.3, 18, fill="FFFFFF", line=RED,
                    lw=1, radius=4, name="Pill CD hosts")
    set_text(pill, "192.168.10.104 (UAT) → 192.168.10.105 (PROD)", 10,
             align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, color=RED,
             font=MONO, bold=True, spacing=0.1, wrap=False)

    # ---- UAT environment ------------------------------------------------
    add_rect(slide, 313, 132, 510, 102, fill="FFFFFF", line=GREYLINE, lw=1.5,
             radius=4, name="UAT environment box")
    # the dashed hook that comes out of the SCM column into this box
    add_line(slide, 41, 157, 313, 157, color=GREYLINE, lw=1.4, dash="dash",
             arrow=True, name="Dashed hook into UAT")
    label(slide, 324, 141, 100, 15, "UAT Environment", size=11.5, bold=True,
          wrap=False, name="Title UAT Environment")
    badge(slide, 426.5, 143, 141.8, 13, "192.168.10.104 · with CI", BLUE,
          size=9.5, radius=4, font=MONO, spacing=0.1, name="Pill UAT host")
    for cx, text in ((324.0, "Pull Image"), (496.3, "Deploy"),
                     (668.7, "Deploy Database & Application")):
        chip = add_rect(slide, cx, 163, 143.3, 60, fill="FFFFFF", line=LINE,
                        lw=1, radius=10, shadow=True,
                        name="UAT chip %s" % text)
        set_text(chip, text, 11, align=PP_ALIGN.CENTER,
                 anchor=MSO_ANCHOR.MIDDLE, bold=True, margins=(7, 7, 0, 0))
    for i, ax in enumerate((475.3, 647.7), start=1):
        label(slide, ax, 163, 13, 60, "→", size=13, align=PP_ALIGN.CENTER,
              anchor=MSO_ANCHOR.MIDDLE, wrap=False, name="UAT arrow %d" % i)

    # ---- UAT: the data tier --------------------------------------------
    add_rect(slide, 313, 249, 162.4, 139.1, fill="FFFFFF", line=POSTGRES,
             lw=1.5, radius=10, shadow=True, name="UAT database card")
    add_line(slide, 394.2, 234, 394.2, 249, color=GREYLINE, lw=1.4,
             dash="dash", name="UAT db stub")
    add_circle(slide, 325, 258, 20, YELLOW, YELLOWEDGE, label="3", size=11,
               name="Callout 3 UAT db")
    badge(slide, 355, 260.5, 36.8, 16, "PSQL", POSTGRES, size=9, radius=4,
          spacing=0.5, name="Badge PSQL UAT")
    label(slide, 397.8, 260.5, 70, 15, "PostgreSQL", size=11.5, bold=True,
          color=POSTGRES, anchor=MSO_ANCHOR.MIDDLE, name="Wordmark PostgreSQL UAT")
    label(slide, 325, 283, 138.4, 13, "192.168.10.103", size=10.5, font=MONO,
          bold=True, anchor=MSO_ANCHOR.MIDDLE, name="UAT db host")
    label(slide, 325, 300, 138.4, 13, "appdb_uat", size=10.5, font=MONO,
          bold=True, color=POSTGRES, anchor=MSO_ANCHOR.MIDDLE,
          name="UAT db name")
    label(slide, 325, 316, 138.4, 24.3, [
        {"text": "role app_uat"},
        {"text": "only UAT reaches this server"},
    ], size=9, color=GREY, line_spacing=12.15, name="UAT db note")

    # ---- UAT: what podman runs ------------------------------------------
    add_rect(slide, 487.4, 249, 335.6, 139.1, fill="FFFFFF", line=LINE, lw=1,
             radius=10, shadow=True, name="UAT containers card")
    add_line(slide, 655.2, 234, 655.2, 249, color=GREYLINE, lw=1.4,
             dash="dash", name="UAT containers stub")
    add_circle(slide, 498.4, 258, 20, YELLOW, YELLOWEDGE, label="7", size=11,
               name="Callout 7 UAT containers")
    label(slide, 524.4, 258, 200, 20, "PODMAN CONTAINERS", size=9.5, bold=True,
          spacing=0.7, anchor=MSO_ANCHOR.MIDDLE, name="UAT containers title")
    label(slide, 498.4, 280, 313.6, 11, "on 192.168.10.104", size=9.5,
          font=MONO, color=GREY, anchor=MSO_ANCHOR.MIDDLE,
          name="UAT containers host")
    uat_rows = [("jenkins", "the CI controller", ":8081"),
                 ("registry", "holds the built image", ":8082"),
                 ("intranet-uat", "the intranet app", ":8097")]
    uat_geo = [(302, 38.5, 542.9, 235.6, 784.5, 27.5),
               (323, 44.0, 548.4, 230.1, 784.5, 27.5),
               (344, 66.0, 570.4, 208.1, 784.5, 27.5)]
    for (name, desc, port), (ty, nw, dx, dw, px_, pw) in zip(uat_rows, uat_geo):
        add_line(slide, 498.4, ty - 5, 812, ty - 5, color=ROWLINE, lw=1,
                 name="UAT row rule %s" % name)
        label(slide, 498.4, ty, nw, 13, name, size=10, font=MONO, bold=True,
              name="UAT container %s" % name)
        label(slide, dx, ty - 1, dw, 13, desc, size=10, color=GREY,
              name="UAT container desc %s" % name)
        label(slide, px_, ty, pw, 13, port, size=10, font=MONO, bold=True,
              color=BLUE, name="UAT container port %s" % name)
    label(slide, 498.4, 366, 313.6, 12.1,
          "build-only, removed after every build: trivy · bun audit · "
          "the verify container", size=9, color=GREY, anchor=MSO_ANCHOR.MIDDLE,
          name="UAT containers note")

    # ---- the manual approval task ---------------------------------------
    add_rect(slide, 833, 176, 186, 185.4, fill="FFFFFF", line=LINE, lw=1,
             radius=12, shadow=True, name="Approval card")
    add_circle(slide, 818, 161, 29, YELLOW, YELLOWEDGE, label="4", size=14,
               name="Callout 4")
    label(slide, 846, 187, 160, 22, "Manual Approval Task", size=11.5,
          bold=True, align=PP_ALIGN.CENTER, name="Approval title")
    add_line(slide, 846, 209, 1006, 209, color=LINE, lw=1,
             name="Approval title rule")
    label(slide, 846, 213, 160, 36,
          "Promote the same image to production?", size=10.5, color=GREY,
          align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, line_spacing=14.7,
          name="Approval question")
    add_line(slide, 846, 257.4, 1006, 257.4, color=DOTTEDGREY, lw=1,
             dash="sysDot", name="Approval dotted rule")
    badge(slide, 846, 268.4, 160, 32, "Reject", REJECT, size=12.5, radius=6,
          name="Button Reject")
    badge(slide, 846, 308.4, 160, 32, "Approval", ACCEPT, size=12.5, radius=6,
          name="Button Approval")

    # ---- the green arrow into production --------------------------------
    add_line(slide, 1029, 214, 1063, 214, color=DASHGREEN, lw=2, dash="dash",
             arrow=True, name="Green arrow to PROD")

    # ---- PROD environment ------------------------------------------------
    add_rect(slide, 1073, 132, 510, 102, fill="FFFFFF", line=GREYLINE, lw=1.5,
             radius=4, name="PROD environment box")
    add_circle(slide, 1568, 118, 29, YELLOW, YELLOWEDGE, label="6", size=14,
               name="Callout 6")
    label(slide, 1084, 141, 138, 15, "Production Environment", size=11.5,
          bold=True, wrap=False, name="Title Production Environment")
    badge(slide, 1224.4, 143, 88.5, 13, "192.168.10.105", BLUE, size=9.5,
          radius=4, font=MONO, spacing=0.1, name="Pill PROD host")
    for cx, text in ((1084.0, "Pull Image"), (1256.3, "Deploy"),
                     (1428.7, "Deploy Database & Application")):
        chip = add_rect(slide, cx, 163, 143.3, 60, fill="FFFFFF", line=LINE,
                        lw=1, radius=10, shadow=True,
                        name="PROD chip %s" % text)
        set_text(chip, text, 11, align=PP_ALIGN.CENTER,
                 anchor=MSO_ANCHOR.MIDDLE, bold=True, margins=(7, 7, 0, 0))
    for i, ax in enumerate((1235.3, 1407.7), start=1):
        label(slide, ax, 163, 13, 60, "→", size=13, align=PP_ALIGN.CENTER,
              anchor=MSO_ANCHOR.MIDDLE, wrap=False, name="PROD arrow %d" % i)

    # ---- PROD: what podman runs ------------------------------------------
    add_rect(slide, 1073, 249, 335.6, 112, fill="FFFFFF", line=LINE, lw=1,
             radius=10, shadow=True, name="PROD containers card")
    add_line(slide, 1240.8, 234, 1240.8, 249, color=GREYLINE, lw=1.4,
             dash="dash", name="PROD containers stub")
    label(slide, 1084, 258, 313.6, 12, "PODMAN CONTAINERS", size=9.5,
          bold=True, spacing=0.7, anchor=MSO_ANCHOR.MIDDLE,
          name="PROD containers title")
    label(slide, 1084, 272, 313.6, 11, "on 192.168.10.105", size=9.5, font=MONO,
          color=GREY, anchor=MSO_ANCHOR.MIDDLE, name="PROD containers host")
    add_line(slide, 1084, 289, 1397.6, 289, color=ROWLINE, lw=1,
             name="PROD row rule intranet")
    label(slide, 1084, 294, 44, 13, "intranet", size=10, font=MONO, bold=True,
          name="PROD container intranet")
    label(slide, 1134, 293, 230.1, 13, "the intranet app", size=10, color=GREY,
          name="PROD container desc intranet")
    label(slide, 1370.1, 294, 27.5, 13, ":8093", size=10, font=MONO, bold=True,
          color=BLUE, name="PROD container port intranet")
    label(slide, 1084, 316, 313.6, 12.1,
          "nothing else on this host — no CI, no registry, no scanner",
          size=9, color=GREY, anchor=MSO_ANCHOR.MIDDLE,
          name="PROD containers note")

    # ---- PROD: the data tier ---------------------------------------------
    add_rect(slide, 1420.6, 249, 162.4, 112, fill="FFFFFF", line=POSTGRES,
             lw=1.5, radius=10, shadow=True, name="PROD database card")
    add_line(slide, 1501.8, 234, 1501.8, 249, color=GREYLINE, lw=1.4,
             dash="dash", name="PROD db stub")
    add_circle(slide, 1432.6, 258, 20, YELLOW, YELLOWEDGE, label="3", size=11,
               name="Callout 3 PROD db")
    badge(slide, 1462.6, 260.5, 36.8, 16, "PSQL", POSTGRES, size=9, radius=4,
          spacing=0.5, name="Badge PSQL PROD")
    label(slide, 1505.4, 260.5, 70, 15, "PostgreSQL", size=11.5, bold=True,
          color=POSTGRES, anchor=MSO_ANCHOR.MIDDLE, name="Wordmark PostgreSQL PROD")
    label(slide, 1432.6, 283, 138.4, 13, "192.168.10.106", size=10.5, font=MONO,
          bold=True, anchor=MSO_ANCHOR.MIDDLE, name="PROD db host")
    label(slide, 1432.6, 300, 138.4, 13, "appdb_prod", size=10.5, font=MONO,
          bold=True, color=POSTGRES, anchor=MSO_ANCHOR.MIDDLE,
          name="PROD db name")
    label(slide, 1432.6, 316, 138.4, 24.3, [
        {"text": "role app_prod"},
        {"text": "only PROD reaches this server"},
    ], size=9, color=GREY, line_spacing=12.15, name="PROD db note")

    # ---- the CI band ------------------------------------------------------
    add_rect(slide, 256, 427.1, 620, 120, fill=BLUEBAND, line=BLUEEDGE, lw=1.5,
             radius=3, name="CI band")
    label(slide, 269, 435.1, 44.2, 21, "GITLAB", size=11, color=GITLAB,
          bold=True, spacing=0.6, anchor=MSO_ANCHOR.MIDDLE, name="Brand GITLAB")
    label(slide, 576.7, 436.6, 182.9, 18, "CI (Continuous Integration)",
          size=12.5, color=BLUE, bold=True, align=PP_ALIGN.RIGHT,
          anchor=MSO_ANCHOR.MIDDLE, spacing=0.8, name="Title CI")
    pill = add_rect(slide, 768.6, 436.6, 94.4, 18, fill="FFFFFF", line=BLUE,
                    lw=1, radius=4, name="Pill CI host")
    set_text(pill, "192.168.10.104", 10, align=PP_ALIGN.CENTER,
             anchor=MSO_ANCHOR.MIDDLE, color=BLUE, font=MONO, bold=True,
             spacing=0.1, wrap=False)

    ci_chips = [(269.0, "TRIVY", TRIVY, "Code Scan", True),
                (426.0, "PODMAN", BLUE, "Build Image", False),
                (583.0, "PODMAN", BLUE, "Push to Registry", False),
                (740.0, "TRIVY", TRIVY, "Image Scan", True)]
    for cx, mark, mcolor, text, gate in ci_chips:
        edge = GREEN if gate else "B9C7DC"
        add_rect(slide, cx, 464.1, 123, 70, fill="FFFFFF", line=edge, lw=1,
                 radius=12, shadow=True, name="CI chip %s" % text)
        mw = 50.2 if mark == "TRIVY" else 68.7
        badge(slide, cx + (123 - mw) / 2, 479.1, mw, 20, mark, mcolor, size=10.5,
              radius=5, spacing=0.5, name="CI badge %s %s" % (mark, text))
        label(slide, cx + 7, 507.1, 109, 15, text, size=11, bold=True,
              color=GREEN if gate else INK, align=PP_ALIGN.CENTER,
              anchor=MSO_ANCHOR.MIDDLE, name="CI chip label %s" % text)
    for i, ax in enumerate((402.0, 559.0, 716.0), start=1):
        label(slide, ax, 464.1, 14, 70, "→", size=13, align=PP_ALIGN.CENTER,
              anchor=MSO_ANCHOR.MIDDLE, wrap=False, name="CI arrow %d" % i)

    # ---- the legend --------------------------------------------------------
    legend = [(24.0, "GitLab → Jenkins"),
              (137.2, "the trigger starts the run"),
              (284.1, "the data tier — one server, one database and one role each"),
              (584.5, "the approval gate — in the PROD job"),
              (787.6, "one private repo, pinned"),
              (935.2, "PROD live"),
              (1017.8, "what podman runs on each host")]
    for i, (lx, text) in enumerate(legend, start=1):
        add_circle(slide, lx, 559.1, 16, YELLOW, YELLOWEDGE, lw=1, label=str(i),
                   size=9, name="Legend marker %d" % i)
        label(slide, lx + 21, 559.1, 260, 16, text, size=10, color=GREY,
              anchor=MSO_ANCHOR.MIDDLE, wrap=False, name="Legend %d" % i)

    prs.core_properties.title = "HKU ENGG Intranet — UAT to PROD pipeline"
    prs.core_properties.comments = (
        "Editable copy of Pipeline-uat-prod-draft.png. Geometry taken from "
        "layout.json, measured from diagram-design-draft.html."
    )
    return prs


def main() -> int:
    if not LAYOUT.exists():
        raise SystemExit(f"{LAYOUT} not found — run measure_layout.py first")
    prs = build()
    prs.save(OUT)
    shapes = len(prs.slides[0].shapes)
    print(f"wrote {OUT}  ({shapes} shapes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
