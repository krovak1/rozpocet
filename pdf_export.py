# -*- coding: utf-8 -*-
"""Export do PDF (A4) – měsíc, rok na jednu stranu, celý rok. Vzhled Mušle: tmavá hlavička, karty, grafy, kategorie s ikonami.

Ikony dodává `provider(kind, *args) -> PNG bytes` (v aplikaci z Qt, jinak třeba z cairosvg):
  ("chip", ikona, barva) · ("month", číslo_měsíce) · ("logo",)
"""
import io
import sys
from datetime import datetime
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from db import MONTHS, fmt, calc_month, calc_year
from kategorie import info as cat_info

W, H = A4
M = 36
HEAD = 92
P = dict(text="#1c1e35", muted="#6a6782", border="#ddd7e8", soft="#f4f1f9", accent="#3d4a8f", accent2="#7b5aa6",
         ok="#17876a", danger="#c0334f", dark="#232a5c", white="#ffffff")
FONT, FONT_B = "RS", "RS-B"
_fonts_ready = False


def _register_fonts():
    global _fonts_ready, FONT, FONT_B
    if _fonts_ready:
        return
    bases = [Path(__file__).resolve().parent / "fonts"]
    if getattr(sys, "_MEIPASS", None):
        bases.insert(0, Path(sys._MEIPASS) / "fonts")
    for b in bases:
        r, bd = b / "NotoSans-Regular.ttf", b / "NotoSans-Bold.ttf"
        if r.exists() and bd.exists():
            pdfmetrics.registerFont(TTFont("RS", str(r)))
            pdfmetrics.registerFont(TTFont("RS-B", str(bd)))
            _fonts_ready = True
            return
    for r, bd in (("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
                  ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/segoeuib.ttf")):
        if Path(r).exists() and Path(bd).exists():
            pdfmetrics.registerFont(TTFont("RS", r))
            pdfmetrics.registerFont(TTFont("RS-B", bd))
            _fonts_ready = True
            return
    FONT, FONT_B = "Helvetica", "Helvetica-Bold"  # bez českých znaků – nouzově
    _fonts_ready = True


def col(h, a=None):
    c = HexColor(h)
    return c


def money(v):
    return fmt(v)


def signed(v):
    return ("+" if v >= 0 else "") + fmt(v)


def czdate(d):
    return f"{d.day}. {d.month}. {d.year}"


class Icons:
    def __init__(self, provider):
        self.provider, self.cache = provider, {}

    def get(self, *key):
        if key not in self.cache:
            self.cache[key] = ImageReader(io.BytesIO(self.provider(*key)))
        return self.cache[key]


class Doc:
    def __init__(self, target, icons, owner="", total=0, title="Rozpočet"):
        _register_fonts()
        self.c = canvas.Canvas(target, pagesize=A4)
        self.c.setTitle(title)
        self.c.setAuthor(owner or "Rozpočet")
        self.c.setCreator("Rozpočet (PyQt6)")
        self.icons, self.owner, self.total, self.page = icons, owner, total, 1
        self.created = czdate(datetime.now())

    # ---- základní kreslení
    def text(self, x, y, s, size=9, color=P["text"], bold=False, align="l", alpha=1.0):
        c = self.c
        c.setFont(FONT_B if bold else FONT, size)
        c.setFillColor(col(color))
        if alpha < 1:
            c.setFillAlpha(alpha)
        {"l": c.drawString, "r": c.drawRightString, "c": c.drawCentredString}[align](x, y, s)
        if alpha < 1:
            c.setFillAlpha(1)

    def clip(self, s, size, maxw, bold=False):
        f = FONT_B if bold else FONT
        if pdfmetrics.stringWidth(s, f, size) <= maxw:
            return s
        while s and pdfmetrics.stringWidth(s + "…", f, size) > maxw:
            s = s[:-1]
        return s + "…"

    def rrect(self, x, y, w, h, r, fill=None, stroke=None, lw=0.8, alpha=1.0):
        c = self.c
        if fill:
            c.setFillColor(col(fill))
        if stroke:
            c.setStrokeColor(col(stroke))
            c.setLineWidth(lw)
        if alpha < 1:
            c.setFillAlpha(alpha)
        c.roundRect(x, y, w, h, r, stroke=1 if stroke else 0, fill=1 if fill else 0)
        if alpha < 1:
            c.setFillAlpha(1)

    def img(self, key, x, y, size):
        self.c.drawImage(self.icons.get(*key), x, y, size, size, mask="auto")

    def chip(self, cat_key, x, y, size):
        ci = cat_info(cat_key)
        self.img(("chip", ci.icon, ci.color), x, y, size)

    # ---- hlavička a patička
    def header(self, title, subtitle, month=None):
        c = self.c
        c.saveState()
        p = c.beginPath()
        p.rect(0, H - HEAD, W, HEAD)
        c.clipPath(p, stroke=0, fill=0)
        c.linearGradient(0, H - HEAD, W, H, (col("#222a63"), col(P["accent"]), col(P["accent2"])), (0, 0.55, 1))
        c.setFillColor(col("#ffffff"))
        c.setFillAlpha(0.07)
        c.circle(W - 70, H - 10, 90, stroke=0, fill=1)
        c.circle(W - 190, H - HEAD + 6, 46, stroke=0, fill=1)
        c.circle(60, H - HEAD - 14, 52, stroke=0, fill=1)
        c.restoreState()
        self.rrect(0, H - HEAD - 3, W, 3, 0, fill=P["accent2"], alpha=0.55)
        self.img(("logo",), M, H - HEAD + 25, 42)
        self.text(M + 56, H - 44, title, 21, "#ffffff", True)
        self.text(M + 56, H - 62, subtitle, 9.5, "#e4e7f7")
        right = W - M
        if month:
            self.img(("month", month), right - 48, H - HEAD + 22, 48)
            right -= 62
        if self.owner:
            self.text(right, H - 44, self.owner, 11, "#ffffff", True, "r")
        self.text(right, H - 62, f"Vytvořeno {self.created}", 8.5, "#e4e7f7", False, "r")
        return H - HEAD - 18

    def mini_header(self, title):
        c = self.c
        c.saveState()
        p = c.beginPath()
        p.rect(0, H - 40, W, 40)
        c.clipPath(p, stroke=0, fill=0)
        c.linearGradient(0, H - 40, W, H, (col("#222a63"), col(P["accent"]), col(P["accent2"])), (0, 0.55, 1))
        c.restoreState()
        self.text(M, H - 25, title, 12, "#ffffff", True)
        self.text(W - M, H - 25, "pokračování", 8.5, "#e4e7f7", False, "r")
        return H - 40 - 18

    def footer(self):
        c = self.c
        c.setStrokeColor(col(P["border"]))
        c.setLineWidth(0.7)
        c.line(M, 34, W - M, 34)
        self.text(M, 21, "Rozpočet" + (f"  ·  {self.owner}" if self.owner else ""), 8, P["muted"])
        self.text(W - M, 21, f"Strana {self.page}" + (f" / {self.total}" if self.total else ""), 8, P["muted"], False, "r")

    def new_page(self, mini_title=None):
        self.footer()
        self.c.showPage()
        self.page += 1
        return self.mini_header(mini_title) if mini_title else H - 40

    def save(self):
        self.footer()
        self.c.save()
        return self.page

    # ---- prvky
    def section(self, x, y, s, alpha=1.0):
        self.text(x, y, s.upper(), 7.8, P["muted"], True)

    def kpi_row(self, y_top, items):
        n = len(items)
        gap = 12
        w = (W - 2 * M - gap * (n - 1)) / n
        h = 64
        for i, (label, value, color, icon, sub) in enumerate(items):
            x = M + i * (w + gap)
            self.rrect(x + 1, y_top - h - 1.5, w, h, 11, fill="#e9e6f2")  # jemný stín
            self.rrect(x, y_top - h, w, h, 11, fill="#ffffff", stroke=P["border"])
            self.rrect(x, y_top - h + 12, 3.2, h - 24, 1.6, fill=color)
            self.text(x + 14, y_top - 19, label.upper(), 7.5, P["muted"], True)
            small = n > 3  # čtyři úzké karty: menší ikona vedle popisku, aby nezakrývala částku
            size, room = 16.5, w - 14 - (8 if small else 44)
            while size > 8 and pdfmetrics.stringWidth(value, FONT_B, size) > room:
                size -= 0.5
            self.text(x + 14, y_top - 42, value, size, color, True)
            if sub:
                self.text(x + 14, y_top - 56, sub, 7.5, P["muted"])
            isz = 17 if small else 26
            self.img(("chip", icon, color), x + w - isz - (7 if small else 12), y_top - isz - (7 if small else 12), isz)
        return y_top - h

    def ie_bars(self, y_top, inc, exp, est=False):
        lw, vw = 52, 128
        x0, x1 = M + lw, W - M - vw
        mx = max(inc, exp, 1)
        for i, (lab, val, color, is_inc) in enumerate((("Příjmy", inc, P["ok"], True), ("Výdaje", exp, P["danger"], False))):
            y = y_top - 20 - i * 26
            self.text(M, y + 5, lab, 9, P["muted"], True)
            self.rrect(x0, y, x1 - x0, 17, 8, fill="#ece9f4")
            fw = (x1 - x0) * val / mx
            if fw > 0:
                self.rrect(x0, y, max(fw, 12), 17, 8, fill=color, alpha=0.5 if (is_inc and est) else 1.0)
            self.text(x1 + 12, y + 5, money(val) + (" (odhad)" if is_inc and est else ""), 9.5, P["text"], True)
        return y_top - 66

    def cat_block(self, x, y_top, w, title, items, rows=6, cols=1):
        """pruh podílů + legenda s ikonami (ve více sloupcích); vrací spodní y"""
        self.section(x, y_top - 8, title)
        items = [(k, a) for k, a in items if a > 0]  # vratky (záporné součty) se do podílů nepočítají
        total = sum(a for _, a in items)
        by = y_top - 28
        if total <= 0:
            self.rrect(x, by, w, 11, 5, fill="#ece9f4")
            self.text(x, by - 18, "Zatím nic.", 9, P["muted"])
            return by - 26
        shown = items[:rows]
        rest = sum(a for _, a in items[rows:])
        segs = [(cat_info(k).color, a) for k, a in shown] + ([("#8a94a3", rest)] if rest > 0 else [])
        gap = 2
        usable = w - gap * (len(segs) - 1)
        widths = [max(5, usable * a / total) for _, a in segs]
        k = usable / sum(widths)
        sx = x
        for (cl, _), sw in zip(segs, [v * k for v in widths]):
            self.rrect(sx, by, sw, 11, min(5, sw / 2), fill=cl)
            sx += sw + gap
        top = by - 14
        entries = [(k, cat_info(k).label, a) for k, a in shown] + ([("ostatni", "Další", rest)] if rest > 0 else [])
        per = -(-len(entries) // cols)
        cgap = 26
        cw = (w - cgap * (cols - 1)) / cols
        bottom = top
        for i, (k, label, a) in enumerate(entries):
            cx = x + (i // per) * (cw + cgap)
            y = top - 18 * (i % per + 1)
            if label == "Další":
                self.img(("chip", "dots", "#8a94a3"), cx, y - 1.5, 16)
            else:
                self.chip(k, cx, y - 1.5, 16)
            pct = f"{a / total * 100:.0f} %"
            self.text(cx + cw, y + 3, pct, 8, P["muted"], False, "r")
            self.text(cx + cw - 30, y + 3, money(a), 8.8, P["text"], True, "r")
            self.text(cx + 23, y + 3, self.clip(label, 8.8, cw - 23 - 30 - 62), 8.8, P["text"])
            bottom = min(bottom, y)
        return bottom - 6

    def item_table(self, y_top, title, rows, kind, cats, rh, mini_title, total_label, x=M, w=None, avail_bottom=48):
        """Tabulka položek s ikonou kategorie; při nedostatku místa pokračuje na další stránce."""
        w = w or (W - 2 * x)
        cw_amt, cw_cat = 92, 150
        sub = sum(a for _, _, a in rows)

        def head(y):
            self.section(x, y - 9, title)
            self.text(x + w, y - 9, f"{len(rows)} položek", 7.8, P["muted"], False, "r")
            y -= 18
            self.text(x + 26, y - 12, "POLOŽKA", 7.3, P["muted"], True)
            self.text(x + w - cw_amt - cw_cat + 6, y - 12, "KATEGORIE", 7.3, P["muted"], True)
            self.text(x + w - 8, y - 12, "ČÁSTKA", 7.3, P["muted"], True, "r")
            self.c.setStrokeColor(col(P["accent"]))
            self.c.setLineWidth(1.4)
            self.c.line(x, y - 18, x + w, y - 18)
            return y - 18

        if y_top - 36 - max(rh, 20) - 24 < avail_bottom:  # hlavička bez řádků by zůstala sama dole na stránce
            y_top = self.new_page(mini_title)
        y = head(y_top)
        if not rows:
            self.text(x + 8, y - 15, "Žádné položky.", 9, P["muted"])
            return y - 26
        isz = min(14, rh - 3)
        for i, (iid, name, amt) in enumerate(rows):
            if y - rh < avail_bottom + rh + 4:
                y = self.new_page(mini_title)
                y = head(y)
            if i % 2 == 1:
                self.rrect(x, y - rh, w, rh, 0, fill="#f7f5fb")
            key = cats.get(iid)
            self.chip(key, x + 6, y - rh + (rh - isz) / 2, isz)
            fs = 8.8 if rh >= 14 else 8
            ty = y - rh + (rh - fs) / 2 + 1.6
            self.text(x + 26, ty, self.clip(name, fs, w - 26 - cw_amt - cw_cat - 6), fs)
            self.text(x + w - cw_amt - cw_cat + 6, ty, self.clip(cat_info(key).label, fs, cw_cat - 12), fs, P["muted"])
            self.text(x + w - 8, ty, money(amt), fs, P["text"], True, "r")
            y -= rh
        self.c.setStrokeColor(col(P["border"]))
        self.c.setLineWidth(0.8)
        self.c.line(x, y, x + w, y)
        self.text(x + 26, y - 14, total_label, 9, P["text"], True)
        self.text(x + w - 8, y - 14, money(sub), 9.5, P["text"], True, "r")
        return y - 24


# ====================================================================== stránky
def _cats_sorted(d):
    return sorted(d.items(), key=lambda x: -x[1])


def month_page(doc, db, year, month, use_est):
    md = db.month(year, month)
    c = calc_month(md, use_est)
    y = doc.header(f"{MONTHS[month - 1]} {year}", "Měsíční přehled příjmů a výdajů", month)
    y = doc.kpi_row(y, [
        ("Příjmy", money(c["income"]), P["ok"], "arrowup", "vč. odhadu" if c["estimated"] else (f"z toho mimořádné {money(c['extra'])}" if c["extra"] else "")),
        ("Výdaje", money(c["exp"]), P["danger"], "arrowdown", f"{len(md['expenses'])} položek"),
        ("Saldo", signed(c["saldo"]), P["ok"] if c["saldo"] >= 0 else P["danger"], "scale", "zbývá" if c["saldo"] >= 0 else "schodek"),
    ]) - 16
    y = doc.ie_bars(y, c["income"], c["exp"], c["estimated"]) - 6
    exp = {}
    for iid, _, a in md["expenses"]:
        exp[md["cats"][iid]] = exp.get(md["cats"][iid], 0) + a
    y = doc.cat_block(M, y, W - 2 * M, "Výdaje podle kategorií", _cats_sorted(exp), 8, 2) - 8
    ne, nx = len(md["expenses"]), len(md["extras"])
    fixed = (18 + 20 + 26) + ((18 + 20 + 26) if nx else 0)
    rh = max(12.5, min(18.0, (y - 52 - fixed) / max(ne + nx, 1)))
    title = f"{MONTHS[month - 1]} {year}"
    y = doc.item_table(y, "Výdaje", md["expenses"], "expense", md["cats"], rh, title, "Celkem výdaje")
    if nx:
        y = doc.item_table(y, "Mimořádné příjmy", md["extras"], "extra", md["cats"], rh, title, "Celkem mimořádné příjmy")


def year_page(doc, db, year, use_est):
    data = db.year_data(year)
    tot, per = calc_year(data, use_est)
    y = doc.header(f"Rok {year}", "Roční přehled příjmů a výdajů")
    y = doc.kpi_row(y, [
        ("Výdaje", money(tot["exp"]), P["danger"], "arrowdown", f"průměr {money(tot['exp'] / 12)} / měsíc"),
        ("Běžné příjmy", money(tot["base"]), P["ok"], "arrowup", f"vč. odhadu pro {tot['estimated_months']} měs." if tot["estimated_months"] else ""),
        ("Mimořádné příjmy", money(tot["extra"]), P["accent2"], "star", ""),
        ("Saldo", signed(tot["saldo"]), P["ok"] if tot["saldo"] >= 0 else P["danger"], "scale", f"průměr {signed(tot['saldo'] / 12)} / měsíc"),
    ]) - 14

    # --- sloupcový graf po měsících
    ch_h = 118
    doc.section(M, y - 8, "Příjmy a výdaje po měsících")
    for k, (lab, cl) in enumerate((("Příjmy", P["ok"]), ("Výdaje", P["danger"]))):
        lx = W - M - 130 + k * 66
        doc.rrect(lx, y - 9, 8, 8, 2.5, fill=cl)
        doc.text(lx + 12, y - 8, lab, 8, P["text"])
    bot_y = y - 26 - ch_h
    mx = max([max(per[m]["income"], per[m]["exp"]) for m in range(1, 13)] + [1])
    import math
    raw = mx / 4
    mag = 10 ** math.floor(math.log10(raw))
    step = next(mm * mag for mm in (1, 2, 2.5, 5, 10) if raw <= mm * mag)
    n = math.ceil(mx / step)
    topv = step * n
    px0, px1 = M + 34, W - M
    for i in range(n + 1):
        gy = bot_y + ch_h * i / n
        doc.c.setStrokeColor(col("#e6e2f0"))
        doc.c.setLineWidth(0.6)
        doc.c.line(px0, gy, px1, gy)
        v = step * i
        doc.text(px0 - 5, gy - 2.5, f"{v / 1000:g} k" if v >= 1000 else f"{v:g}", 7, P["muted"], False, "r")
    gw = (px1 - px0) / 12
    bw = gw * 0.30
    for m in range(1, 13):
        gx = px0 + gw * (m - 1) + gw / 2
        for k, (val, cl) in enumerate(((per[m]["income"], P["ok"]), (per[m]["exp"], P["danger"]))):
            bh = ch_h * val / topv
            if bh > 0.5:
                doc.rrect(gx - bw - 0.8 if k == 0 else gx + 0.8, bot_y, bw, bh, 2, fill=cl, alpha=0.5 if (k == 0 and per[m]["estimated"]) else 1.0)
        doc.img(("month", m), gx - 7, bot_y - 20, 14)
        doc.text(gx, bot_y - 29, MONTHS[m - 1][:3], 6.8, P["muted"], False, "c")
    y = bot_y - 42

    # --- kategorie: koláč + legenda
    cats = [(k, a) for k, a in db.category_group_totals(year, "expense") if a > 0]
    total = sum(a for _, a in cats)
    doc.section(M, y - 8, "Výdaje podle kategorií")
    cy, R = y - 28 - 56, 56
    cx = M + 62
    shown = cats[:8]
    rest = sum(a for _, a in cats[8:])
    segs = [(cat_info(k).color, a) for k, a in shown] + ([("#8a94a3", rest)] if rest > 0 else [])
    if total > 0:
        acc = 0.0
        for cl, a in segs:
            ext = 360.0 * a / total
            doc.c.setFillColor(col(cl))
            doc.c.setStrokeColor(col("#ffffff"))
            doc.c.setLineWidth(1)
            doc.c.wedge(cx - R, cy - R, cx + R, cy + R, 90 - acc - ext, ext, stroke=1, fill=1)
            acc += ext
        doc.c.setFillColor(col("#ffffff"))
        doc.c.circle(cx, cy, R * 0.60, stroke=0, fill=1)
        doc.text(cx, cy + 2, "CELKEM", 6.8, P["muted"], True, "c")
        doc.text(cx, cy - 10, money(tot["exp"]), 8.4, P["text"], True, "c")
    lx0 = M + 150
    colw = (W - M - lx0 - 18) / 2
    entries = [(k, cat_info(k).label, a) for k, a in shown] + ([("ostatni", "Další", rest)] if rest > 0 else [])
    for i, (k, label, a) in enumerate(entries):
        cxl = lx0 + (i // 5) * (colw + 18)
        yy = y - 40 - (i % 5) * 22
        if label == "Další":
            doc.img(("chip", "dots", "#8a94a3"), cxl, yy - 2, 17)
        else:
            doc.chip(k, cxl, yy - 2, 17)
        doc.text(cxl + 24, yy + 7, doc.clip(label, 8.6, colw - 24), 8.6, P["text"], True)
        doc.text(cxl + 24, yy - 3, f"{money(a)}  ·  {a / total * 100:.0f} %", 7.6, P["muted"])
    y = cy - R - 16

    # --- tabulka měsíců
    doc.section(M, y - 8, "Přehled měsíců")
    y -= 18
    tw = W - 2 * M
    c_inc, c_exp, c_sal = M + 150, M + 245, M + 340
    doc.text(M + 30, y - 12, "MĚSÍC", 7.3, P["muted"], True)
    doc.text(c_inc + 70, y - 12, "PŘÍJMY", 7.3, P["muted"], True, "r")
    doc.text(c_exp + 70, y - 12, "VÝDAJE", 7.3, P["muted"], True, "r")
    doc.text(c_sal + 70, y - 12, "SALDO", 7.3, P["muted"], True, "r")
    doc.c.setStrokeColor(col(P["accent"]))
    doc.c.setLineWidth(1.4)
    doc.c.line(M, y - 18, M + tw, y - 18)
    y -= 18
    rh = 17
    bx0, bx1 = M + 440, M + tw - 8
    for m in range(1, 13):
        cc = per[m]
        if m % 2 == 0:
            doc.rrect(M, y - rh, tw, rh, 0, fill="#f7f5fb")
        doc.img(("month", m), M + 6, y - rh + 2, 13)
        ty = y - rh + 5.2
        doc.text(M + 30, ty, MONTHS[m - 1], 8.8, P["text"], True)
        doc.text(c_inc + 70, ty, money(cc["income"]) + ("*" if cc["estimated"] else ""), 8.6, P["muted"] if cc["estimated"] else P["text"], False, "r")
        doc.text(c_exp + 70, ty, money(cc["exp"]), 8.6, P["text"], False, "r")
        doc.text(c_sal + 70, ty, signed(cc["saldo"]), 8.6, P["ok"] if cc["saldo"] >= 0 else P["danger"], True, "r")
        for k, (val, cl) in enumerate(((cc["income"], P["ok"]), (cc["exp"], P["danger"]))):
            by = y - rh + 9.2 - k * 5.4
            doc.rrect(bx0, by, bx1 - bx0, 3.6, 1.8, fill="#e6e2f0")
            if val > 0:
                doc.rrect(bx0, by, max(3, (bx1 - bx0) * val / mx), 3.6, 1.8, fill=cl, alpha=0.5 if (k == 0 and cc["estimated"]) else 1.0)
        y -= rh
    doc.c.setStrokeColor(col(P["border"]))
    doc.c.setLineWidth(0.8)
    doc.c.line(M, y, M + tw, y)
    doc.text(M + 30, y - 14, "Celkem", 9, P["text"], True)
    doc.text(c_inc + 70, y - 14, money(tot["income"]), 9, P["text"], True, "r")
    doc.text(c_exp + 70, y - 14, money(tot["exp"]), 9, P["text"], True, "r")
    doc.text(c_sal + 70, y - 14, signed(tot["saldo"]), 9, P["ok"] if tot["saldo"] >= 0 else P["danger"], True, "r")
    if tot["estimated_months"]:
        doc.text(M, y - 32, "* měsíc bez skutečného příjmu – počítáno s odhadem", 7.5, P["muted"])


def export_pdf(db, year, mode, path, provider, month=None, owner="", use_est=True):
    """mode: 'month' | 'year' (jedna strana) | 'full' (souhrn + všech 12 měsíců). Vrací počet stran."""
    icons = Icons(provider)

    def build(target, total):
        doc = Doc(target, icons, owner, total, title=f"Rozpočet {year}")
        if mode == "month":
            month_page(doc, db, year, month, use_est)
        elif mode == "year":
            year_page(doc, db, year, use_est)
        else:
            year_page(doc, db, year, use_est)
            for m in range(1, 13):
                doc.new_page()
                doc.c.setPageSize(A4)
                month_page(doc, db, year, m, use_est)
        return doc.save()

    pages = build(io.BytesIO(), 0)
    return build(str(path), pages)
