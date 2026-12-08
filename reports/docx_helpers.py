"""python-docx helpers for the VoltBalance final report (Namal milestone style: green headings, gold rules)."""

from __future__ import annotations

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

GREEN = RGBColor(0x1E, 0x7B, 0x46)
GOLD = "D4A72C"
INK = RGBColor(0x1A, 0x1A, 0x1A)
MUTED = RGBColor(0x55, 0x5F, 0x6D)
HEAD_FILL = "1E7B46"
ALT_FILL = "E7F2EA"
FONT = "Times New Roman"
_COUNTERS: dict[str, int] = {}


def _set_font(run, size=None, bold=None, italic=None, color=None, font=FONT):
    run.font.name = font
    run._element.rPr.rFonts.set(qn("w:eastAsia"), font)
    if size:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    if color is not None:
        run.font.color.rgb = color


def new_document() -> Document:
    doc = Document()
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
    sec.left_margin = sec.right_margin = Cm(2.3)
    sec.top_margin, sec.bottom_margin = Cm(2.2), Cm(2.0)
    st = doc.styles["Normal"]
    st.font.name = FONT
    st.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    st.font.size = Pt(11.5)
    st.paragraph_format.space_after = Pt(6)
    st.paragraph_format.line_spacing = 1.15
    for lvl, size in ((1, 16), (2, 13), (3, 12)):
        h = doc.styles[f"Heading {lvl}"]
        h.font.name = FONT
        h.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
        h.element.rPr.rFonts.set(qn("w:ascii"), FONT)
        h.element.rPr.rFonts.set(qn("w:hAnsi"), FONT)
        for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            if h.element.rPr.rFonts.get(qn(attr)) is not None:
                del h.element.rPr.rFonts.attrib[qn(attr)]
        h.font.size = Pt(size)
        h.font.bold = True
        h.font.italic = False
        h.font.color.rgb = GREEN if lvl < 3 else INK
        h.paragraph_format.space_before = Pt(14 if lvl == 1 else 10)
        h.paragraph_format.space_after = Pt(6)
        h.paragraph_format.keep_with_next = True
    cap = doc.styles["Caption"]
    cap.font.name = FONT
    cap.font.size = Pt(10)
    cap.font.italic = True
    cap.font.bold = False
    cap.font.color.rgb = MUTED
    return doc


def hrule(doc, color=GOLD, size=18):
    p = doc.add_paragraph()
    pPr = p._p.get_or_add_pPr()
    bdr = OxmlElement("w:pBdr")
    b = OxmlElement("w:bottom")
    b.set(qn("w:val"), "single")
    b.set(qn("w:sz"), str(size))
    b.set(qn("w:space"), "1")
    b.set(qn("w:color"), color)
    bdr.append(b)
    pPr.append(bdr)
    return p


def para(doc, text="", size=None, bold=False, italic=False, align=None, color=None, space_after=None, style=None):
    p = doc.add_paragraph(style=style)
    if text:
        add_rich(p, text, size=size, bold=bold, italic=italic, color=color)
    if align == "center":
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    elif align == "justify" or align is None:
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    if space_after is not None:
        p.paragraph_format.space_after = Pt(space_after)
    return p


def add_rich(p, text, size=None, bold=False, italic=False, color=None):
    """Very small markup: **bold** and `code` segments."""
    import re

    parts = re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text)
    for part in parts:
        if not part:
            continue
        if part.startswith("**"):
            r = p.add_run(part[2:-2])
            _set_font(r, size, True, italic, color)
        elif part.startswith("`"):
            r = p.add_run(part[1:-1])
            _set_font(r, (size or 11.5) - 1.5, bold, italic, RGBColor(0x0F, 0x3D, 0x5C), font="Consolas")
        else:
            r = p.add_run(part)
            _set_font(r, size, bold, italic, color)
    return p


def bullets(doc, items, style="List Bullet"):
    for it in items:
        p = doc.add_paragraph(style=style)
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.space_after = Pt(3)
        add_rich(p, it)


def heading(doc, text, level=1):
    return doc.add_heading(text, level=level)


def _field(p, instr: str, placeholder: str = ""):
    r = p.add_run()
    f1 = OxmlElement("w:fldChar")
    f1.set(qn("w:fldCharType"), "begin")
    r._r.append(f1)
    r2 = p.add_run()
    it = OxmlElement("w:instrText")
    it.set(qn("xml:space"), "preserve")
    it.text = instr
    r2._r.append(it)
    r3 = p.add_run()
    f2 = OxmlElement("w:fldChar")
    f2.set(qn("w:fldCharType"), "separate")
    r3._r.append(f2)
    r4 = p.add_run(placeholder)
    r5 = p.add_run()
    f3 = OxmlElement("w:fldChar")
    f3.set(qn("w:fldCharType"), "end")
    r5._r.append(f3)
    return r4


def toc(doc, instr='TOC \\o "1-2" \\h \\z \\u', placeholder="Right-click → Update field to build the table."):
    p = doc.add_paragraph()
    _field(p, instr, placeholder)
    return p


def caption(doc, kind: str, text: str):
    """Numbered caption with a SEQ field (so Word can build lists of figures/tables)."""
    p = doc.add_paragraph(style="Caption")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(f"{kind} ")
    _set_font(r, 10, False, True, MUTED)
    _COUNTERS[kind] = _COUNTERS.get(kind, 0) + 1
    num = _field(p, f"SEQ {kind} \\* ARABIC", str(_COUNTERS[kind]))
    _set_font(num, 10, False, True, MUTED)
    r2 = p.add_run(f". {text}")
    _set_font(r2, 10, False, True, MUTED)
    return p


def figure(doc, path, text, width_cm=16.0):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(str(path), width=Cm(width_cm))
    caption(doc, "Figure", text)


def _shade(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcPr.append(shd)


def _cell_margins(table, cm=0.12):
    tblPr = table._tbl.tblPr
    mar = OxmlElement("w:tblCellMar")
    for side in ("top", "bottom", "left", "right"):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:w"), str(int(cm * 567)))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tblPr.append(mar)


def table(doc, header, rows, caption_text=None, widths_cm=None, size=9.5, align_right_from=None, bold_cells=None):
    """Green header row, light-green banding, caption ABOVE the table (report convention)."""
    if caption_text:
        c = caption(doc, "Table", caption_text)
        c.paragraph_format.keep_with_next = True
    t = doc.add_table(rows=1, cols=len(header))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.style = doc.styles["Table Grid"]
    _cell_margins(t)
    for i, h in enumerate(header):
        cell = t.rows[0].cells[i]
        cell.text = ""
        r = cell.paragraphs[0].add_run(str(h))
        _set_font(r, size, True, False, RGBColor(0xFF, 0xFF, 0xFF))
        _shade(cell, HEAD_FILL)
    trPr = t.rows[0]._tr.get_or_add_trPr()
    th = OxmlElement("w:tblHeader")
    th.set(qn("w:val"), "true")
    trPr.append(th)
    bold_cells = bold_cells or set()
    for ri, row in enumerate(rows):
        cells = t.add_row().cells
        for ci, v in enumerate(row):
            cells[ci].text = ""
            par = cells[ci].paragraphs[0]
            r = par.add_run(str(v))
            _set_font(r, size, (ri, ci) in bold_cells, False, INK)
            if align_right_from is not None and ci >= align_right_from:
                par.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            if ri % 2 == 1:
                _shade(cells[ci], ALT_FILL)
    if widths_cm:
        for row in t.rows:
            for i, w in enumerate(widths_cm):
                row.cells[i].width = Cm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


def page_break(doc):
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def header_footer(section, header_text):
    section.different_first_page_header_footer = True
    hp = section.header.paragraphs[0]
    hp.text = ""
    r = hp.add_run(header_text)
    _set_font(r, 9, False, True, MUTED)
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    fp = section.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    num = _field(fp, "PAGE", "1")
    _set_font(num, 10, False, False, MUTED)


def new_section(doc):
    return doc.add_section(WD_SECTION.NEW_PAGE)
