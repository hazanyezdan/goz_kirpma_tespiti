"""Sunum için tasarım yardımcıları (python-pptx).

Beyaz zemin, tek vurgu rengi (gül pembesi), koyu gri metin, ince çizgili kart ve tablolar.
build_sunum.py bu dosyadaki fonksiyonlarla slaytları kurar.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt
from pygments.lexers import PythonLexer
from pygments.token import Comment, Keyword, Name, Number, Operator, String, Token

PINK = RGBColor(0xD9, 0x4A, 0x7A)
PINK_LIGHT = RGBColor(0xFB, 0xE9, 0xEF)
PINK_BG = RGBColor(0xFD, 0xF1, 0xF5)
DARK = RGBColor(0x33, 0x33, 0x33)
MID = RGBColor(0x6B, 0x6B, 0x6B)
LIGHT = RGBColor(0x9A, 0x9A, 0x9A)
LINE = RGBColor(0xDD, 0xDD, 0xDD)
CODE_BG = RGBColor(0xF6, 0xF6, 0xF6)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

FONT = "Calibri"
MONO = "Consolas"
FOOTER = "Sayısal Görüntü İşleme · Göz Kırpma Tespiti"

SW, SH = 13.333, 7.5  # 16:9 (inç)
MX = 0.6  # yatay kenar boşluğu
CONTENT_TOP = 1.55
CONTENT_BOTTOM = 6.85


MIN_PT = 12  # projeksiyonda okunurluk: hiçbir yazı 12 pt'den küçük olmaz


def tr_upper(t: str) -> str:
    """Türkçe büyük harf: i → İ (Python'un upper() noktasız I verir)."""
    return t.replace("i", "İ").upper()


class Deck:
    def __init__(self) -> None:
        self.prs = Presentation()
        self.prs.slide_width = Inches(SW)
        self.prs.slide_height = Inches(SH)
        self.blank = self.prs.slide_layouts[6]
        self.page = 0
        self.notes: list[tuple[int, str, str, str]] = []  # (sayfa, başlık, konuşmacı, not)

    def _new(self):
        self.page += 1
        return self.prs.slides.add_slide(self.blank)

    def _set_notes(self, s, title: str, speaker: str, notes: str) -> None:
        text = f"[{speaker}] {notes.strip()}" if speaker else notes.strip()
        s.notes_slide.notes_text_frame.text = text
        self.notes.append((self.page, title, speaker, notes.strip()))

    # -- slayt türleri ------------------------------------------------------
    def content(self, label: str, title: str, speaker: str, notes: str):
        s = self._new()
        text(s, MX, 0.38, 9, 0.3, tr_upper(label), 12, PINK, bold=True, spacing=200)
        text(s, MX, 0.66, SW - 2 * MX, 0.7, title, 30, DARK, bold=True)
        line(s, MX, 7.02, SW - MX, 7.02, LINE, 0.75)
        text(s, MX, 7.07, 8, 0.3, f"{FOOTER} · {self.page}", 12, LIGHT)
        self._set_notes(s, title, speaker, notes)
        return s

    def divider(self, num: str, title: str, speaker: str, sub: str, notes: str):
        s = self._new()
        rect(s, 0, 0, SW, SH, fill=PINK)
        text(s, 0.9, 1.35, 6, 2.2, num, 150, WHITE, bold=True)
        text(s, 0.95, 3.75, 11, 1.0, title, 54, WHITE, bold=True)
        text(s, 0.98, 4.75, 11, 0.6, sub, 22, WHITE)
        line(s, 0.98, 5.65, 3.2, 5.65, WHITE, 1.5)
        text(s, 0.98, 5.8, 8, 0.4, f"ANLATAN: {tr_upper(speaker)}", 14, WHITE, bold=True, spacing=200)
        self._set_notes(s, f"{num} {title}", speaker, notes)
        return s

    def plain(self, title: str, speaker: str, notes: str):
        s = self._new()
        self._set_notes(s, title, speaker, notes)
        return s

    def save(self, path: Path) -> None:
        self.prs.save(path)


# -- temel şekiller -----------------------------------------------------------
def _no_shadow(shape) -> None:
    """Tema stilini (gölge, kalın çizgi) kaldırır; dolgu ve çizgi açıkça verilir."""
    el = shape._element
    style = el.find(qn("p:style"))
    if style is not None:
        el.remove(style)
    sp_pr = el.spPr
    sp_pr.append(sp_pr.makeelement(qn("a:effectLst"), {}))


def rect(s, x, y, w, h, fill=None, border=None, border_w=0.75, rounded=False, radius=0.06):
    shp = s.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE,
        Inches(x),
        Inches(y),
        Inches(w),
        Inches(h),
    )
    if rounded:
        shp.adjustments[0] = radius
    if fill is None:
        shp.fill.background()
    else:
        shp.fill.solid()
        shp.fill.fore_color.rgb = fill
    if border is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = border
        shp.line.width = Pt(border_w)
    _no_shadow(shp)
    shp.text_frame.text = ""
    return shp


def line(s, x1, y1, x2, y2, color=LINE, width=0.75):
    c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = color
    c.line.width = Pt(width)
    _no_shadow(c)
    return c


def arrow(s, x1, y1, x2, y2, color=MID, width=1.5):
    c = line(s, x1, y1, x2, y2, color, width)
    ln = c.line._get_or_add_ln()
    ln.append(ln.makeelement(qn("a:tailEnd"), {"type": "triangle", "w": "med", "len": "med"}))
    return c


def _style_run(r, size, color, bold=False, italic=False, font=FONT, spacing=None):
    f = r.font
    f.size = Pt(max(size, MIN_PT))
    f.color.rgb = color
    f.bold = bold
    f.italic = italic
    f.name = font
    if spacing is not None:
        r._r.get_or_add_rPr().set("spc", str(spacing))


def text(
    s,
    x,
    y,
    w,
    h,
    content,
    size=18,
    color=DARK,
    bold=False,
    italic=False,
    align=PP_ALIGN.LEFT,
    anchor=MSO_ANCHOR.TOP,
    spacing=None,
    font=FONT,
    line_spacing=None,
    margin=0.0,
):
    """Metin kutusu. `content`: str, ya da paragraf listesi; paragraf = str veya
    (metin, {stil}) parçalarından oluşan liste."""
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.auto_size = None
    for side in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(tf, side, Inches(margin))
    tf.vertical_anchor = anchor
    paras = content if isinstance(content, list) else [content]
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        if line_spacing:
            p.line_spacing = line_spacing
        runs = para if isinstance(para, list) else [(para, {})]
        for chunk in runs:
            t, st = (chunk, {}) if isinstance(chunk, str) else chunk
            r = p.add_run()
            r.text = t
            _style_run(
                r,
                st.get("size", size),
                st.get("color", color),
                st.get("bold", bold),
                st.get("italic", italic),
                st.get("font", font),
                st.get("spacing", spacing),
            )
    return tb


def bullets(s, x, y, w, h, items, size=20, color=DARK, gap=10, marker_color=PINK):
    """Madde listesi; işaret pembe kare. Öğe: str veya (kalın kısım, normal kısım)."""
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    for side in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(tf, side, 0)
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(gap)
        r = p.add_run()
        r.text = "■  "
        _style_run(r, size * 0.6, marker_color)
        if isinstance(item, tuple):
            r = p.add_run()
            r.text = item[0]
            _style_run(r, size, color, bold=True)
            r = p.add_run()
            r.text = item[1]
            _style_run(r, size, color)
        else:
            r = p.add_run()
            r.text = item
            _style_run(r, size, color)
    return tb


def label(s, x, y, t, color=PINK, size=12, w=5):
    return text(s, x, y, w, 0.3, tr_upper(t), size, color, bold=True, spacing=150)


def card(s, x, y, w, h, top_label=None, title=None, body=None, body_size=15, title_size=19, fill=WHITE, border=LINE):
    rect(s, x, y, w, h, fill=fill, border=border, rounded=True)
    cy = y + 0.18
    if top_label:
        label(s, x + 0.22, cy, top_label, w=w - 0.4)
        cy += 0.32
    if title:
        text(s, x + 0.22, cy, w - 0.44, 0.5, title, title_size, DARK, bold=True)
        cy += 0.48 if title_size <= 20 else 0.6
    if body:
        text(s, x + 0.22, cy, w - 0.44, h - (cy - y) - 0.1, body, body_size, MID, line_spacing=1.05)


def neden(s, x, y, w, h, sentence, size=15, title="NEDEN?"):
    rect(s, x, y, w, h, fill=PINK_BG, border=PINK, border_w=1.0, rounded=True)
    label(s, x + 0.22, y + 0.15, title, w=w - 0.4)
    text(s, x + 0.22, y + 0.46, w - 0.44, h - 0.55, sentence, size, DARK, line_spacing=1.05)


def stat(s, x, y, w, h, number, caption, num_size=44, cap_size=13, border=LINE):
    rect(s, x, y, w, h, fill=WHITE, border=border, rounded=True)
    text(s, x + 0.2, y + 0.12, w - 0.4, h * 0.58, number, num_size, PINK, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    text(s, x + 0.2, y + h * 0.62, w - 0.4, h * 0.36, caption, cap_size, MID, line_spacing=1.0)


def image(s, path, x, y, w=None, h=None, border=False):
    """Görseli (x, y, w, h) kutusuna en-boy oranını koruyarak sığdırır ve ortalar."""
    with Image.open(path) as im:
        iw, ih = im.size
    ar = iw / ih
    if w is not None and h is not None:
        if w / h > ar:  # kutu daha geniş: yüksekliğe sığdır
            nw, nh = h * ar, h
        else:
            nw, nh = w, w / ar
        nx, ny = x + (w - nw) / 2, y + (h - nh) / 2
    elif w is not None:
        nw, nh, nx, ny = w, w / ar, x, y
    else:
        nw, nh, nx, ny = h * ar, h, x, y
    pic = s.shapes.add_picture(str(path), Inches(nx), Inches(ny), Inches(nw), Inches(nh))
    if border:
        pic.line.color.rgb = LINE
        pic.line.width = Pt(0.75)
    return nx, ny, nw, nh


def table(
    s,
    x,
    y,
    col_w,
    rows,
    size=14,
    row_h=0.42,
    header=True,
    highlight=(),
    align=None,
    bold_cols=(),
    head_size=None,
    row_heights=None,
):
    """Çizgili sade tablo: üst/alt çizgi, başlık altı ince çizgi; vurgulanan satır açık pembe."""
    total_w = sum(col_w)
    align = align or ["l"] + ["c"] * (len(col_w) - 1)
    heights = row_heights or [row_h] * len(rows)
    cy = y
    line(s, x, cy, x + total_w, cy, DARK, 1.0)
    for ri, row in enumerate(rows):
        rh = heights[ri]
        is_head = header and ri == 0
        if ri in highlight:
            rect(s, x, cy, total_w, rh, fill=PINK_LIGHT)
        cx = x
        for ci, cell in enumerate(row):
            al = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER, "r": PP_ALIGN.RIGHT}[align[ci]]
            fs = (head_size or size - 1) if is_head else size
            col = MID if is_head else DARK
            b = is_head or ci in bold_cols or (ri in highlight and ci == 0)
            if isinstance(cell, tuple):  # (metin, renk)
                cell, col = cell
            text(
                s,
                cx + 0.08,
                cy,
                col_w[ci] - 0.16,
                rh,
                cell,
                fs,
                col,
                bold=b,
                align=al,
                anchor=MSO_ANCHOR.MIDDLE,
            )
            cx += col_w[ci]
        cy += rh
        if is_head:
            line(s, x, cy, x + total_w, cy, MID, 0.75)
        elif ri < len(rows) - 1:
            line(s, x, cy, x + total_w, cy, LINE, 0.5)
    line(s, x, cy, x + total_w, cy, DARK, 1.0)
    return cy


# -- kod bloğu ----------------------------------------------------------------
_TOKEN_COLORS = [
    (Comment, RGBColor(0x8A, 0x8A, 0x8A)),
    (String, RGBColor(0x2E, 0x7D, 0x32)),
    (Number, RGBColor(0xB3, 0x5C, 0x00)),
    (Keyword, RGBColor(0x7B, 0x3F, 0xA0)),
    (Name.Function, RGBColor(0x1F, 0x5F, 0xAD)),
    (Name.Builtin, RGBColor(0x1F, 0x5F, 0xAD)),
    (Name.Class, RGBColor(0x1F, 0x5F, 0xAD)),
    (Operator.Word, RGBColor(0x7B, 0x3F, 0xA0)),
]


def _color_for(ttype):
    for base, col in _TOKEN_COLORS:
        if ttype in base:
            return col
    return DARK


def code(s, x, y, w, src: str, highlight=(), size=12, title=None, pad=0.14):
    """Pygments ile renklendirilmiş kod. `highlight`: 1'den başlayan satır numaraları
    (açık pembe zemin + solda pembe çubuk). Satır yüksekliği sabit tutulur ki vurgu
    şeritleri satırlarla hizalansın."""
    lines = src.strip("\n").split("\n")
    lh = size * 1.32 / 72  # inç
    top = y
    if title:
        text(s, x, y, w, 0.3, title, 12, MID, bold=True, font=MONO)
        top = y + 0.3
    h = len(lines) * lh + 2 * pad
    rect(s, x, top, w, h, fill=CODE_BG)
    for n in highlight:
        ly = top + pad + (n - 1) * lh
        rect(s, x, ly, w, lh, fill=PINK_LIGHT)
        rect(s, x, ly, 0.06, lh, fill=PINK)
    tb = s.shapes.add_textbox(Inches(x + 0.22), Inches(top + pad), Inches(w - 0.3), Inches(h - 2 * pad))
    tf = tb.text_frame
    tf.word_wrap = True  # kapalıyken LibreOffice kutuyu büyütüp metni kaydırıyor
    tf.auto_size = None
    tf.vertical_anchor = MSO_ANCHOR.TOP
    for side in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(tf, side, 0)
    lexer = PythonLexer(stripnl=False, ensurenl=False)
    for i, ln in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.line_spacing = Pt(size * 1.32)
        p.space_before = Pt(0)
        p.space_after = Pt(0)
        if not ln:
            r = p.add_run()
            r.text = " "
            _style_run(r, size, DARK, font=MONO)
            continue
        for ttype, val in lexer.get_tokens(ln):
            if val == "\n":
                continue
            r = p.add_run()
            r.text = val
            _style_run(
                r,
                size,
                _color_for(ttype),
                italic=ttype in Comment,
                bold=ttype in Keyword and ttype is not Token.Keyword.Constant,
                font=MONO,
            )
    return top + h


def emu(v):
    return Emu(v)
