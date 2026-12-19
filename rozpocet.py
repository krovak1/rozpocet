# -*- coding: utf-8 -*-
"""Rozpočet (PyQt6). Databáze rozpocet.db leží vedle programu."""
import math
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import Qt, QRectF, QSize, QTimer, QUrl, QBuffer, QByteArray, QIODevice, QLibraryInfo, QLocale, QTranslator, QT_VERSION_STR, PYQT_VERSION_STR
from PyQt6.QtGui import QPainter, QColor, QFont, QPen, QBrush, QShortcut, QKeySequence, QIcon, QDesktopServices
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QFrame, QLabel, QPushButton, QVBoxLayout,
                             QHBoxLayout, QGridLayout, QStackedWidget, QButtonGroup, QComboBox, QScrollArea,
                             QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView, QListWidget,
                             QListWidgetItem, QLineEdit, QSpinBox, QPlainTextEdit, QCheckBox, QMessageBox,
                             QInputDialog, QFileDialog, QGraphicsDropShadowEffect, QStyledItemDelegate, QStyle,
                             QTabWidget, QDialog, QMenu, QFormLayout, QBoxLayout)

import vzhled  # noqa: F401
import ikony  # noqa: F401  (doplní ikony do vzhled.ICONS)
from ikony import month_pixmap, logo_pixmap, chip_pixmap
from kategorie import cats as cat_list, info as cat_info, detect as cat_detect
from vzhled import THEMES, THEME_ORDER, stylesheet, icon, NavButton, hline
from db import DB, DB_NAME, MONTHS, fmt, num, calc_month, calc_year, parse_bulk, parse_amount, app_dir

VERSION = "1.0.1"
PALETTE = ["#FF6384", "#36A2EB", "#FFCE56", "#4BC0C0", "#9966FF", "#FF9F40", "#FF6B6B", "#4ECDC4", "#45B7D1", "#96CEB4"]
ALIGN_R = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


def signed(v):
    return ("+" if v >= 0 else "") + fmt(v)


# ====================================================================== grafy (kreslené, bez dalších knihoven)
class DonutChart(QWidget):
    """Koláč s legendou. V úzkém widgetu je koláč nahoře a legenda pod ním."""
    STACK_W = 470

    def __init__(self, theme):
        super().__init__()
        self.theme, self.data, self.sum_all = theme, [], 0
        self.setMinimumHeight(260)

    def set_data(self, data):
        """data = [(název, částka, barva)]; záporné součty (vratky) se do koláče nekreslí, ale do „Celkem“ patří."""
        self.sum_all = sum(x[1] for x in data)
        self.data = [x for x in data if x[1] > 0]
        self._fit_height()
        self.update()

    def _fit_height(self):
        need = 260 if self.width() >= self.STACK_W else 216 + len(self.data) * 24 + 8
        if self.minimumHeight() != need:
            self.setMinimumHeight(need)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit_height()

    def paintEvent(self, _e):
        t = self.theme()
        pal = t.get("palette", PALETTE)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        total = sum(item[1] for item in self.data)
        if total <= 0:
            p.setPen(QColor(t["muted"]))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Žádná data")
            p.end()
            return
        stacked = w < self.STACK_W
        if stacked:
            side = max(80, min(200, w - 24))
            ox, cy = (w - side) / 2, 8 + side / 2
            lx, y0, lw = 12, 8 + side + 12, w - 24
        else:
            side = max(80, min(h - 16, w * 0.42))
            ox, cy = 8, h / 2
            lx, y0, lw = 8 + side + 20, h / 2 - len(self.data) * 12, w - (8 + side + 20) - 10
        thick = side * 0.2
        rect = QRectF(ox + thick / 2, cy - side / 2 + thick / 2, side - thick, side - thick)
        start = 90 * 16
        for i, item in enumerate(self.data):
            v = item[1]
            span = -int(round(v / total * 360 * 16))
            pen = QPen(QColor(item[2] if len(item) > 2 else pal[i % len(pal)]), thick)
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            p.setPen(pen)
            p.drawArc(rect, start, span)
            start += span
        f = QFont(self.font())
        f.setPixelSize(11)
        p.setFont(f)
        p.setPen(QColor(t["muted"]))
        p.drawText(QRectF(ox, cy - 22, side, 18), Qt.AlignmentFlag.AlignCenter, "Celkem")
        f.setPixelSize(15)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(t["text"]))
        p.drawText(QRectF(ox, cy - 2, side, 22), Qt.AlignmentFlag.AlignCenter, fmt(self.sum_all))
        # legenda
        f.setPixelSize(12)
        f.setBold(False)
        p.setFont(f)
        fm = p.fontMetrics()
        row = 24
        for i, item in enumerate(self.data):
            n, v = item[0], item[1]
            y = y0 + i * row
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(item[2] if len(item) > 2 else pal[i % len(pal)]))
            p.drawEllipse(QRectF(lx, y + 7, 10, 10))
            p.setPen(QColor(t["text"]))
            share = f"{v / total * 100:.0f} %"
            tw = fm.horizontalAdvance(share)
            name_w = max(20, lw - 18 - tw - 8)
            p.drawText(QRectF(lx + 18, y, name_w, row), Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText(n, Qt.TextElideMode.ElideRight, int(name_w)))
            p.setPen(QColor(t["muted"]))
            p.drawText(QRectF(lx + lw - tw, y, tw, row), ALIGN_R, share)
        p.end()


class BarChart(QWidget):
    def __init__(self, theme):
        super().__init__()
        self.theme, self.exp, self.inc = theme, [0] * 12, [0] * 12
        self.on_click = None
        self.setMinimumHeight(260)

    def mousePressEvent(self, e):
        if self.on_click and e.button() == Qt.MouseButton.LeftButton:
            left, right = 44, 8
            gw = (self.width() - left - right) / 12
            idx = int((e.position().x() - left) // gw) if gw > 0 else -1
            if 0 <= idx < 12:
                self.on_click(idx + 1)

    def set_data(self, exp, inc):
        self.exp, self.inc = [max(0, v) for v in exp], [max(0, v) for v in inc]
        self.update()

    @staticmethod
    def _scale(v):
        if v <= 0:
            return 1000, 4
        raw = v / 4
        mag = 10 ** math.floor(math.log10(raw))
        step = next(m * mag for m in (1, 2, 2.5, 5, 10) if raw <= m * mag)
        n = math.ceil(v / step)
        return step, n

    def paintEvent(self, _e):
        t = self.theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        L, R, T, B = 44, 8, 30, 24
        pw, ph = w - L - R, h - T - B
        step, n = self._scale(max(self.exp + self.inc + [0]))
        top = step * n
        f = QFont(self.font())
        f.setPixelSize(11)
        p.setFont(f)
        for i in range(n + 1):
            y = T + ph - ph * i / n
            p.setPen(QPen(QColor(t["border"]), 1))
            p.drawLine(int(L), int(y), int(w - R), int(y))
            val = step * i
            lab = f"{val / 1000:g} k" if val >= 1000 else f"{val:g}"
            p.setPen(QColor(t["muted"]))
            p.drawText(QRectF(0, y - 8, L - 6, 16), ALIGN_R, lab)
        gw = pw / 12
        bw = gw * 0.32
        cols = (QColor(t["danger"]), QColor(t["accent"]))
        for m in range(12):
            gx = L + gw * m + gw / 2
            for k, val in enumerate((self.exp[m], self.inc[m])):
                bh = ph * (val / top) if top else 0
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(cols[k])
                x = gx - bw - 1 if k == 0 else gx + 1
                p.drawRoundedRect(QRectF(x, T + ph - bh, bw, bh), 2, 2)
            p.setPen(QColor(t["muted"]))
            p.drawText(QRectF(gx - gw / 2, h - B + 4, gw, 16), Qt.AlignmentFlag.AlignCenter, MONTHS[m][:3] if gw >= 34 else str(m + 1))
        x = L
        for k, name in enumerate(("Výdaje", "Příjmy")):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(cols[k])
            p.drawRoundedRect(QRectF(x, 8, 10, 10), 3, 3)
            p.setPen(QColor(t["text"]))
            p.drawText(QRectF(x + 15, 4, 70, 18), Qt.AlignmentFlag.AlignVCenter, name)
            x += 85
        p.end()


# ====================================================================== pomocné prvky
def regrid(grid, items):
    """Přeskládá widgety v QGridLayout: items = [(widget, řádek, sloupec, rozpětí řádků, rozpětí sloupců)]."""
    for it in items:
        grid.removeWidget(it[0])
    for w, r, c, rs, cs in items:
        grid.addWidget(w, r, c, rs, cs)


def icon_only(btn, on):
    """Tlačítko jen s ikonou (text zůstane v tooltipu)."""
    full = btn.property("full_text")
    if not full:
        full = btn.text().strip()
        btn.setProperty("full_text", full)
        btn.setToolTip(full)
    btn.setText("" if on else "  " + full)


def set_margins(layout, mode, wide=(28, 24, 28, 24)):
    m = {"wide": wide, "mid": (20, 18, 20, 18), "narrow": (12, 12, 12, 12)}[mode]
    layout.setContentsMargins(*m)


class ResponsivePage(QWidget):
    """Stránka, která si podle své šířky přepíná rozložení (wide ≥ 980, mid ≥ 720, jinak narrow)."""
    NARROW, WIDE = 720, 980

    def __init__(self):
        super().__init__()
        self.mode = None

    def resizeEvent(self, e):
        super().resizeEvent(e)
        w = e.size().width()
        mode = "narrow" if w < self.NARROW else ("mid" if w < self.WIDE else "wide")
        if mode != self.mode:
            self.mode = mode
            self.on_mode(mode)

    def on_mode(self, mode):
        pass


def scrollable(widget):
    sc = QScrollArea()
    sc.setWidgetResizable(True)
    sc.setFrameShape(QFrame.Shape.NoFrame)
    sc.setWidget(widget)
    return sc


def make_panel():
    fr = QFrame()
    fr.setObjectName("panel")
    lay = QVBoxLayout(fr)
    lay.setContentsMargins(18, 16, 18, 16)
    lay.setSpacing(10)
    return fr, lay


def section(text):
    l = QLabel(text.upper())
    l.setObjectName("section")
    return l


def page_header(title, sub=""):
    box = QVBoxLayout()
    box.setSpacing(2)
    a = QLabel(title)
    a.setObjectName("pagetitle")
    b = QLabel(sub)
    b.setObjectName("pagesub")
    box.addWidget(a)
    box.addWidget(b)
    return box, a, b


def make_table(headers, col1=150):
    tb = QTableWidget(0, len(headers))
    tb.setHorizontalHeaderLabels(headers)
    tb.verticalHeader().setVisible(False)
    tb.verticalHeader().setDefaultSectionSize(32)
    hh = tb.horizontalHeader()
    hh.setFixedHeight(36)
    hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
    for c in range(1, len(headers)):
        hh.setSectionResizeMode(c, QHeaderView.ResizeMode.Fixed)
        tb.setColumnWidth(c, col1)
    tb.setAlternatingRowColors(True)
    tb.setShowGrid(False)
    tb.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    tb.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
    tb.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    tb.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    return tb


def fit_height(tb, rows, rh=32):
    tb.setFixedHeight(36 + max(rows, 1) * rh + 8)


def make_items_table():
    """Tabulka položek: ikona kategorie | položka | kategorie (výběr) | částka."""
    tb = QTableWidget(0, 4)
    tb.setHorizontalHeaderLabels(["", "Položka", "Kategorie", "Částka (Kč)"])
    tb.verticalHeader().setVisible(False)
    tb.verticalHeader().setDefaultSectionSize(40)
    tb.setIconSize(QSize(28, 28))
    hh = tb.horizontalHeader()
    hh.setFixedHeight(36)
    hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
    hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
    for c, wd in ((0, 50), (2, 210), (3, 130)):
        hh.setSectionResizeMode(c, QHeaderView.ResizeMode.Fixed)
        tb.setColumnWidth(c, wd)
    tb.setAlternatingRowColors(True)
    tb.setShowGrid(False)
    tb.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    tb.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
    tb.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    tb.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    return tb


class NoWheelCombo(QComboBox):
    """Kolečko myši v tabulce posouvá stránku, ne kategorii."""

    def wheelEvent(self, e):
        e.ignore()


class NoWheelSpin(QSpinBox):
    """Kolečko myši nad polem posouvá stránku a nemění částku."""

    def __init__(self):
        super().__init__()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def wheelEvent(self, e):
        e.ignore()


def save_path(parent, title, name, flt, ext):
    """Dialog Uložit jako; doplní příponu (některé linuxové dialogy ji nepřidají)."""
    p, _ = QFileDialog.getSaveFileName(parent, title, name, flt)
    if not p or p.lower().endswith(ext):
        return p
    p += ext
    if Path(p).exists() and QMessageBox.question(
            parent, "Soubor existuje", f"Soubor {Path(p).name} už existuje. Přepsat?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
        return ""
    return p


def set_cat(combo, key):
    """Nastaví kategorii; neznámý klíč = poslední položka (Ostatní / Jiný příjem)."""
    i = combo.findData(key)
    combo.setCurrentIndex(i if i >= 0 else combo.count() - 1)


def make_cat_combo(kind, key):
    cb = NoWheelCombo()
    cb.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    cb.setIconSize(QSize(22, 22))
    for c in cat_list(kind):
        cb.addItem(QIcon(chip_pixmap(c.icon, c.color, 22)), c.label, c.key)
    set_cat(cb, key)
    return cb


def fmt_k(v):
    if abs(v) >= 1000:
        return f"{v / 1000:.1f}".replace(".", ",").replace(",0", "") + " k"
    return f"{round(v)}"


def ro_item(text, align=None, color=None, bold=False):
    it = QTableWidgetItem(text)
    it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
    if align:
        it.setTextAlignment(align)
    if color:
        it.setForeground(QBrush(QColor(color)))
    if bold:
        f = it.font()
        f.setBold(True)
        it.setFont(f)
    return it


# ====================================================================== stránka: Přehled
class PrehledPage(ResponsivePage):
    def __init__(self, win):
        super().__init__()
        self.win = win
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        outer.addWidget(sc)
        body = QWidget()
        sc.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(16)
        self.lay = lay

        top = QHBoxLayout()
        self.top = top
        hdr, self.title, self.sub = page_header("Přehled", "")
        top.addLayout(hdr, 1)
        self.b_new = QPushButton("  Přidat rok…")
        self.b_new.setObjectName("primary")
        self.b_new.clicked.connect(win.add_year)
        self.b_del = QPushButton("  Smazat rok")
        self.b_del.setObjectName("danger")
        self.b_del.clicked.connect(win.delete_year)
        self.b_pdf = QPushButton("  PDF roku")
        self.b_pdf.clicked.connect(lambda: win.export.run("year"))
        btnrow = QHBoxLayout()
        btnrow.addWidget(self.b_pdf)
        btnrow.addWidget(self.b_new)
        btnrow.addWidget(self.b_del)
        top.addLayout(btnrow)
        lay.addLayout(top)

        cards = QGridLayout()
        cards.setSpacing(14)
        self.cards_grid = cards
        self.card_frames = []
        self.cards = []
        for name in ("Celkové výdaje", "Běžné příjmy", "Mimořádné příjmy", "Roční saldo"):
            fr = QFrame()
            fr.setObjectName("card")
            cl = QVBoxLayout(fr)
            cl.setContentsMargins(18, 14, 18, 14)
            cl.setSpacing(4)
            head = QHBoxLayout()
            head.addWidget(section(name), 1)
            chip = QLabel()
            chip.setFixedSize(36, 36)
            head.addWidget(chip)
            cl.addLayout(head)
            eff = QGraphicsDropShadowEffect(fr)
            eff.setBlurRadius(26)
            eff.setOffset(0, 5)
            fr.setGraphicsEffect(eff)
            v = QLabel("–")
            v.setObjectName("bigvalue")
            s = QLabel("")
            s.setObjectName("hint")
            cl.addWidget(v)
            cl.addWidget(s)
            cards.addWidget(fr, 0, len(self.cards))
            cards.setColumnStretch(len(self.cards), 1)
            self.card_frames.append(fr)
            self.cards.append((v, s, chip, eff))
        lay.addLayout(cards)

        charts = QHBoxLayout()
        charts.setSpacing(14)
        self.charts = charts
        p1, l1 = make_panel()
        l1.addWidget(self._h3("Výdaje podle kategorií"))
        self.donut = DonutChart(win.theme)
        l1.addWidget(self.donut, 1)
        p2, l2 = make_panel()
        l2.addWidget(self._h3("Měsíční přehled"))
        self.bars = BarChart(win.theme)
        self.bars.on_click = lambda m: QTimer.singleShot(0, lambda: win.open_month(m))
        self.bars.setCursor(Qt.CursorShape.PointingHandCursor)
        l2.addWidget(self.bars, 1)
        charts.addWidget(p1, 1)
        charts.addWidget(p2, 1)
        lay.addLayout(charts)

        p3, l3 = make_panel()
        l3.addWidget(self._h3("Měsíce"))
        self.table = make_table(["Měsíc", "Příjmy", "Výdaje", "Saldo"], 150)
        self.table.setIconSize(QSize(26, 26))
        self.table.verticalHeader().setDefaultSectionSize(38)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.cellClicked.connect(lambda r, c: QTimer.singleShot(0, lambda: win.open_month(r + 1)))
        self.table.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        l3.addWidget(self.table)
        l3.addWidget(self._hint("Klikni na měsíc (nebo na sloupce v grafu) a otevře se jeho detail."))
        lay.addWidget(p3)
        lay.addStretch(1)

    def on_mode(self, mode):
        set_margins(self.lay, mode)
        self.top.setDirection(QBoxLayout.Direction.TopToBottom if mode == "narrow" else QBoxLayout.Direction.LeftToRight)
        cols = 4 if mode == "wide" else 2
        regrid(self.cards_grid, [(fr, i // cols, i % cols, 1, 1) for i, fr in enumerate(self.card_frames)])
        for c in range(4):
            self.cards_grid.setColumnStretch(c, 1 if c < cols else 0)
        self.charts.setDirection(QBoxLayout.Direction.LeftToRight if mode == "wide" else QBoxLayout.Direction.TopToBottom)
        for c in (1, 2, 3):
            self.table.setColumnWidth(c, 150 if mode != "narrow" else 100)

    @staticmethod
    def _h3(t):
        l = QLabel(t)
        l.setObjectName("H3")
        return l

    @staticmethod
    def _hint(t):
        l = QLabel(t)
        l.setObjectName("hint")
        return l

    def refresh(self):
        w = self.win
        t = w.theme()
        y = w.year
        self.title.setText(f"Přehled {y}")
        self.sub.setText("Výdaje a příjmy za celý rok")
        data = w.db.year_data(y)
        tot, per = calc_year(data, w.use_est)
        vals = [(fmt(tot["exp"]), t["danger"], ""),
                (fmt(tot["base"]), t["ok"], f"vč. odhadu pro {tot['estimated_months']} měs." if tot["estimated_months"] else ""),
                (fmt(tot["extra"]), t["ok"], ""),
                (signed(tot["saldo"]), t["ok"] if tot["saldo"] >= 0 else t["danger"],
                 "bez skutečného příjmu počítám odhad" if tot["estimated_months"] else "")]
        for (v, s, chip, eff), (txt, col, sub), ic in zip(self.cards, vals, ("arrowdown", "arrowup", "star", "scale")):
            chip.setPixmap(chip_pixmap(ic, col))
            eff.setColor(QColor(0, 0, 0, 120 if t["dark"] else 38))
            v.setText(txt)
            v.setStyleSheet(f"color:{col};")
            s.setText(sub)
        cats = w.db.category_group_totals(y, "expense")
        top, rest = cats[:9], cats[9:]
        slices = [(cat_info(k).label, a, cat_info(k).color) for k, a in top]
        if len(rest) == 1:
            slices.append((cat_info(rest[0][0]).label, rest[0][1], cat_info(rest[0][0]).color))
        elif rest:  # zbylé kategorie dohromady, aby součet v koláči seděl s kartou
            slices.append(("Další", sum(a for _, a in rest), "#8a94a3"))
        self.donut.set_data(slices)
        self.bars.set_data([per[m]["exp"] for m in range(1, 13)], [per[m]["income"] for m in range(1, 13)])
        tb = self.table
        tb.setRowCount(12)
        fit_height(tb, 12, 38)
        for m in range(1, 13):
            c = per[m]
            mi = ro_item(MONTHS[m - 1], bold=True)
            mi.setIcon(QIcon(month_pixmap(m, 26)))
            tb.setItem(m - 1, 0, mi)
            inc = fmt(c["income"]) + (" (odhad)" if c["estimated"] else "")
            tb.setItem(m - 1, 1, ro_item(inc, ALIGN_R, t["muted"] if c["estimated"] else None))
            tb.setItem(m - 1, 2, ro_item(fmt(c["exp"]), ALIGN_R))
            tb.setItem(m - 1, 3, ro_item(signed(c["saldo"]), ALIGN_R, t["ok"] if c["saldo"] >= 0 else t["danger"], True))
        self.b_new.setIcon(icon("plus", "#ffffff"))
        self.b_del.setIcon(icon("trash", t["danger"]))
        self.b_pdf.setIcon(icon("pdf", t["text"]))


# ====================================================================== grafika měsíce
class IEBars(QWidget):
    """Dva vodorovné pruhy: příjmy a výdaje měsíce – rozdíl je vidět na první pohled."""

    def __init__(self, theme):
        super().__init__()
        self.theme, self.inc, self.exp, self.est = theme, 0, 0, False
        self.setFixedHeight(86)

    def set_data(self, inc, exp, est):
        self.inc, self.exp, self.est = inc, exp, est
        self.update()

    def paintEvent(self, _e):
        t = self.theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        lw, vw = (64, 200) if w >= 520 else (56, 150)
        x0, x1 = lw, max(lw + 40, w - vw)
        mx = max(self.inc, self.exp, 1)
        f = QFont(self.font())
        f.setPixelSize(13)
        fb = QFont(f)
        fb.setBold(True)
        rows = (("Příjmy", self.inc, QColor(t["ok"]), True), ("Výdaje", self.exp, QColor(t["danger"]), False))
        for i, (lab, val, col, is_inc) in enumerate(rows):
            y, bh = 6 + i * 40, 26
            p.setFont(f)
            p.setPen(QColor(t["muted"]))
            p.drawText(QRectF(0, y, lw, bh), Qt.AlignmentFlag.AlignVCenter, lab)
            track = QColor(t["border"])
            track.setAlpha(110)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(track)
            p.drawRoundedRect(QRectF(x0, y, x1 - x0, bh), 9, 9)
            fw = (x1 - x0) * max(0, val) / mx
            if fw > 0:
                if is_inc and self.est:
                    col.setAlpha(120)
                p.setBrush(col)
                p.drawRoundedRect(QRectF(x0, y, max(fw, 10), bh), 9, 9)
            p.setFont(fb)
            p.setPen(QColor(t["text"]))
            p.drawText(QRectF(x1 + 14, y, vw - 14, bh), Qt.AlignmentFlag.AlignVCenter,
                       fmt(val) + (" (odhad)" if is_inc and self.est else ""))
        p.end()


class CatBar(QWidget):
    """Jeden dělený pruh – podíl kategorií."""

    def __init__(self, theme):
        super().__init__()
        self.theme, self.items = theme, []
        self.setFixedHeight(20)

    def set_data(self, items):
        self.items = items
        self.update()

    def paintEvent(self, _e):
        t = self.theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        total = sum(v for _, v in self.items)
        h, w = self.height(), self.width()
        if total <= 0:
            tr = QColor(t["border"])
            tr.setAlpha(110)
            p.setBrush(tr)
            p.drawRoundedRect(QRectF(0, 0, w, h), 8, 8)
            p.end()
            return
        gap = 3
        usable = w - gap * (len(self.items) - 1)
        widths = [max(6.0, usable * v / total) for _, v in self.items]
        k = usable / sum(widths)  # drobné dílky mají minimální šířku, zbytek se srovná, aby pruh nepřetekl
        x = 0.0
        for (col, _), sw in zip(self.items, (x_ * k for x_ in widths)):
            p.setBrush(QColor(col))
            p.drawRoundedRect(QRectF(x, 0, sw, h), 8, 8)
            x += sw + gap
        p.end()


class CategoryOverview(QWidget):
    """Pruh kategorií + legenda s ikonami (název, částka, podíl)."""

    def __init__(self, theme, title, cols=2, limit=6):
        super().__init__()
        self.cols, self.limit = cols, limit
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)
        v.addWidget(section(title))
        self.bar = CatBar(theme)
        v.addWidget(self.bar)
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(14)
        self.grid.setVerticalSpacing(10)
        for c in range(cols):
            self.grid.setColumnStretch(c, 1)
        v.addLayout(self.grid)

    def set_cols(self, cols):
        if cols == self.cols:
            return
        self.cols = cols
        for c in range(3):
            self.grid.setColumnStretch(c, 1 if c < cols else 0)
        if getattr(self, "_last", None):
            self.set_data(*self._last)

    def set_data(self, items, kind):
        self._last = (items, kind)
        while self.grid.count():
            it = self.grid.takeAt(0)
            wdg = it.widget()  # po setParent(None) už it.widget() vrací None (PyQt6 6.12)
            if wdg:
                wdg.setParent(None)
                wdg.deleteLater()
        items = [(k, a) for k, a in items if a > 0]
        total = sum(a for _, a in items)
        entries = [(cat_info(k).label, cat_info(k).icon, cat_info(k).color, a) for k, a in items[:self.limit]]
        rest = sum(a for _, a in items[self.limit:])
        if rest > 0:
            entries.append(("Další", "dots", "#8a94a3", rest))
        self.bar.set_data([(c, a) for _, _, c, a in entries])
        if total <= 0:
            lab = QLabel("Zatím nic.")
            lab.setObjectName("hint")
            self.grid.addWidget(lab, 0, 0)
            return
        for i, (name, ic, col, amt) in enumerate(entries):
            w = QWidget()
            h = QHBoxLayout(w)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(8)
            pic = QLabel()
            pic.setFixedSize(32, 32)
            pic.setPixmap(chip_pixmap(ic, col, 32))
            col_l = QVBoxLayout()
            col_l.setSpacing(0)
            a = QLabel(name)
            a.setObjectName("H3")
            b = QLabel(f"{fmt(amt)} · {amt / total * 100:.0f} %")
            b.setObjectName("hint")
            col_l.addWidget(a)
            col_l.addWidget(b)
            h.addWidget(pic)
            h.addLayout(col_l, 1)
            self.grid.addWidget(w, i // self.cols, i % self.cols)


class MonthDelegate(QStyledItemDelegate):
    """Řádek měsíce: ikona a název s celkovým saldem v závorce (zeleně plus, červeně minus)."""

    def __init__(self, theme):
        super().__init__()
        self.theme, self.mx = theme, 1

    def sizeHint(self, option, index):
        return QSize(0, 54)

    def paint(self, p, option, index):
        d = index.data(Qt.ItemDataRole.UserRole + 1)
        if not d:
            return
        t = self.theme()
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(option.rect).adjusted(4, 2, -4, -2)
        sel = bool(option.state & QStyle.StateFlag.State_Selected)
        hov = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if sel or hov:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(t["sel"] if sel else t["hover"]))
            p.drawRoundedRect(r, 12, 12)
        p.drawPixmap(int(r.x() + 8), int(r.y() + 5), month_pixmap(d["m"], 40))
        x0 = r.x() + 58
        wd = r.right() - 10 - x0
        f = QFont(p.font())
        f.setPixelSize(13)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(t["text"]))
        name = MONTHS[d["m"] - 1]
        p.drawText(QRectF(x0, r.y(), wd, r.height()), Qt.AlignmentFlag.AlignVCenter, name)
        if d.get("saldo") is not None:  # jedno číslo v závorce: celkové saldo (zeleně plus, červeně minus)
            nw = p.fontMetrics().horizontalAdvance(name)
            f.setPixelSize(12)
            p.setFont(f)
            p.setPen(QColor(t["ok"] if d["saldo"] >= 0 else t["danger"]))
            p.drawText(QRectF(x0 + nw + 7, r.y(), max(10.0, wd - nw - 7), r.height()), Qt.AlignmentFlag.AlignVCenter,
                       f"({signed(d['saldo'])})")
        p.restore()


# ====================================================================== stránka: Měsíce
class MesicePage(ResponsivePage):
    TOOLS_W = 1180

    def __init__(self, win):
        super().__init__()
        self.win = win
        self._loading = False
        root = QHBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(18)
        self.root = root

        self.left_box = QWidget()
        left = QVBoxLayout(self.left_box)
        left.setContentsMargins(0, 0, 0, 0)
        hdr, self.title, self.sub = page_header("Měsíce", "")
        left.addLayout(hdr)
        self.list = QListWidget()
        self.delegate = MonthDelegate(win.theme)
        self.list.setItemDelegate(self.delegate)
        self.list.setMouseTracking(True)
        self.list.setFixedWidth(256)
        self.list.currentRowChanged.connect(self.on_select)
        left.addWidget(self.list, 1)
        root.addWidget(self.left_box)

        rightcol = QVBoxLayout()
        rightcol.setSpacing(10)
        # úzké okno: místo seznamu měsíců jen přepínač  ‹ Leden ›
        self.nav_bar = QWidget()
        nbl = QHBoxLayout(self.nav_bar)
        nbl.setContentsMargins(0, 0, 0, 0)
        self.b_prev = QPushButton("‹")
        self.b_next = QPushButton("›")
        for b in (self.b_prev, self.b_next):
            b.setFixedWidth(44)
        self.month_box = QComboBox()
        self.month_box.setIconSize(QSize(22, 22))
        for m in range(1, 13):
            self.month_box.addItem(QIcon(month_pixmap(m, 22)), MONTHS[m - 1], m)
        self.b_prev.clicked.connect(lambda: self.select_month(max(1, self.win.month - 1)))
        self.b_next.clicked.connect(lambda: self.select_month(min(12, self.win.month + 1)))
        self.month_box.activated.connect(lambda i: self.select_month(i + 1))
        nbl.addWidget(self.b_prev)
        nbl.addWidget(self.month_box, 1)
        nbl.addWidget(self.b_next)
        self.nav_bar.setVisible(False)
        rightcol.addWidget(self.nav_bar)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        rightcol.addWidget(sc, 1)
        root.addLayout(rightcol, 1)
        body = QWidget()
        sc.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 8, 0)
        lay.setSpacing(14)

        head = QHBoxLayout()
        self.ico = QLabel()
        self.ico.setFixedSize(48, 48)
        self.lbl_month = QLabel("")
        self.lbl_month.setObjectName("pagetitle")
        self.badge = QLabel("")
        self.badge.setObjectName("badge")
        head.addWidget(self.ico)
        head.addSpacing(6)
        head.addWidget(self.lbl_month)
        head.addWidget(self.badge)
        head.addStretch(1)
        self.b_pdf = QPushButton("  PDF měsíce")
        self.b_pdf.clicked.connect(lambda: win.export.run("month", win.month))
        head.addWidget(self.b_pdf)
        lay.addLayout(head)

        # --- grafický přehled měsíce
        po, lo = make_panel()
        lo.addWidget(section("Přehled měsíce"))
        self.ie = IEBars(win.theme)
        lo.addWidget(self.ie)
        lo.addWidget(hline())
        self.ov_exp = CategoryOverview(win.theme, "Výdaje podle kategorií", cols=3, limit=8)
        lo.addWidget(self.ov_exp)
        lay.addWidget(po)

        # --- příjmy
        pi, li = make_panel()
        li.addWidget(section("Příjmy"))
        g = QGridLayout()
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(8)
        g.addWidget(QLabel("Odhadovaný příjem"), 0, 0)
        self.est = NoWheelSpin()
        self.est.setRange(0, 100_000_000)
        self.est.setSingleStep(1000)
        self.est.setSuffix(" Kč")
        self.est.setGroupSeparatorShown(True)
        self.est.valueChanged.connect(self.on_est)
        g.addWidget(self.est, 0, 1)
        g.addWidget(QLabel("Skutečný příjem"), 1, 0)
        self.real = QLineEdit()
        self.real.setPlaceholderText("Vyplň skutečný")
        self.real.editingFinished.connect(self.on_real)
        g.addWidget(self.real, 1, 1)
        g.setColumnStretch(1, 1)
        li.addLayout(g)
        li.addWidget(hline())
        li.addWidget(self._h4("Mimořádné příjmy"))
        self.t_extra = make_items_table()
        self.t_extra.cellChanged.connect(lambda r, c: self.on_cell("extra", self.t_extra, r, c))
        li.addWidget(self.t_extra)
        self.add_extra, self.ex_name, self.ex_cat, self.ex_amt = self._add_row("Popis (např. Prodej auta)", lambda: self.add("extra"), "extra")
        li.addWidget(self.add_extra)
        self.lbl_income = QLabel("")
        self.lbl_income.setObjectName("H3")
        li.addWidget(self.lbl_income)
        lay.addWidget(pi)

        # --- výdaje
        pe, le = make_panel()
        top = QHBoxLayout()
        top.addWidget(section("Výdaje"), 1)
        self.b_copy = QPushButton("  Zkopírovat z minulého měsíce")
        self.b_copy.setObjectName("tool")
        self.b_copy.clicked.connect(self.copy_prev)
        self.b_delsel = QPushButton("  Smazat vybrané")
        self.b_delsel.setObjectName("tool")
        self.b_delsel.clicked.connect(lambda _=False: self.delete_selected())
        self.b_rec = QPushButton("  Opakované platby")
        self.b_rec.setObjectName("tool")
        self.b_rec.clicked.connect(lambda: win.opakovane.rec.apply_month())
        self.b_tpl = QPushButton("  Šablona")
        self.b_tpl.setObjectName("tool")
        self.tpl_menu = QMenu(self.b_tpl)
        self.tpl_menu.aboutToShow.connect(self.fill_tpl_menu)
        self.b_tpl.setMenu(self.tpl_menu)
        top.addWidget(self.b_rec)
        top.addWidget(self.b_tpl)
        top.addWidget(self.b_copy)
        top.addWidget(self.b_delsel)
        le.addLayout(top)
        self.t_exp = make_items_table()
        self.t_exp.cellChanged.connect(lambda r, c: self.on_cell("expense", self.t_exp, r, c))
        le.addWidget(self.t_exp)
        self.add_exp, self.ex_n, self.ex_c, self.ex_a = self._add_row("Nová položka", lambda: self.add("expense"), "expense")
        le.addWidget(self.add_exp)
        self.lbl_exp = QLabel("")
        self.lbl_exp.setObjectName("H3")
        le.addWidget(self.lbl_exp)
        lay.addWidget(pe)
        lay.addStretch(1)

        for tb in (self.t_exp, self.t_extra):
            QShortcut(QKeySequence(Qt.Key.Key_Delete), tb, activated=lambda tb=tb: self.delete_selected((tb,)),
                      context=Qt.ShortcutContext.WidgetShortcut)

    @staticmethod
    def _h4(t):
        l = QLabel(t)
        l.setObjectName("H3")
        return l

    def _add_row(self, ph, cb, kind):
        w = QWidget()
        h = QGridLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setHorizontalSpacing(8)
        h.setVerticalSpacing(8)
        n = QLineEdit()
        n.setPlaceholderText(ph)
        combo = make_cat_combo(kind, cat_detect(kind, ""))
        combo.setFixedWidth(210)
        combo.manual = False  # ručně zvolenou kategorii už psaní názvu nepřepíše
        combo.activated.connect(lambda _i, c=combo: setattr(c, "manual", True))

        def auto(txt, c=combo, k=kind):
            if not txt:
                c.manual = False
            if not c.manual:
                set_cat(c, cat_detect(k, txt))
        n.textChanged.connect(auto)
        a = QLineEdit()
        a.setPlaceholderText("Částka")
        a.setFixedWidth(130)
        b = QPushButton("Přidat")
        b.setObjectName("primary")
        for x in (n, a):
            x.returnPressed.connect(cb)
        b.clicked.connect(cb)
        h.setColumnStretch(0, 1)

        def reflow(narrow):
            if narrow:
                regrid(h, [(n, 0, 0, 1, 3), (combo, 1, 0, 1, 1), (a, 1, 1, 1, 1), (b, 1, 2, 1, 1)])
            else:
                regrid(h, [(n, 0, 0, 1, 1), (combo, 0, 1, 1, 1), (a, 0, 2, 1, 1), (b, 0, 3, 1, 1)])
        w.reflow = reflow
        reflow(False)
        return w, n, combo, a

    # --- data
    def refresh(self):
        w = self.win
        self.title.setText("Měsíce")
        self.sub.setText(str(w.year))
        self.refresh_list()
        self.sync_box()
        self.load_month()

    def refresh_list(self):
        w = self.win
        data = w.db.year_data(w.year)
        per = {m: calc_month(data[m], w.use_est) for m in range(1, 13)}
        self.delegate.mx = max([max(c["income"], c["exp"]) for c in per.values()] + [1])
        self.list.blockSignals(True)
        self.list.clear()
        for m in range(1, 13):
            c = per[m]
            it = QListWidgetItem()
            saldo = c["saldo"] if (c["income"] or c["exp"]) else None
            it.setData(Qt.ItemDataRole.UserRole + 1, dict(m=m, inc=c["income"], exp=c["exp"], est=c["estimated"], saldo=saldo))
            it.setToolTip(f"{MONTHS[m - 1]}: příjmy {fmt(c['income'])}, výdaje {fmt(c['exp'])}")
            self.list.addItem(it)
        self.list.setCurrentRow(w.month - 1)
        self.list.blockSignals(False)

    def on_select(self, row):
        if row < 0:
            return
        self.win.month = row + 1
        self.sync_box()
        self.load_month()

    def sync_box(self):
        self.month_box.blockSignals(True)
        self.month_box.setCurrentIndex(self.win.month - 1)
        self.month_box.blockSignals(False)
        self.b_prev.setEnabled(self.win.month > 1)
        self.b_next.setEnabled(self.win.month < 12)

    def select_month(self, m):
        if m != self.win.month:
            self.list.setCurrentRow(m - 1)  # vyvolá on_select

    def on_mode(self, mode):
        wide = mode == "wide"
        self.left_box.setVisible(wide)
        self.nav_bar.setVisible(not wide)
        set_margins(self.root, mode)
        self.ov_exp.set_cols({"wide": 3, "mid": 2, "narrow": 1}[mode])
        for row in (self.add_exp, self.add_extra):
            row.reflow(mode == "narrow")
        for tb in (self.t_exp, self.t_extra):
            tb.setColumnHidden(2, mode == "narrow")
            tb.setColumnWidth(0, 50 if mode != "narrow" else 40)
            tb.setColumnWidth(2, 210 if wide else 170)
            tb.setColumnWidth(3, 130 if mode != "narrow" else 100)
        icon_only(self.b_pdf, not wide)
        self.fit_tools()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit_tools()

    def fit_tools(self):
        """Popisky tlačítek nad výdaji jen když se vejdou – jinak by se celý detail měsíce ořízl vpravo."""
        full = self.width() >= self.TOOLS_W
        for b in (self.b_rec, self.b_tpl, self.b_copy, self.b_delsel):
            if b.property("compact") != (not full):
                b.setProperty("compact", not full)
                icon_only(b, not full)

    def fill_items(self, table, rows, kind, cats):
        table.blockSignals(True)
        table.clearContents()
        table.setRowCount(len(rows))
        fit_height(table, len(rows), 40)
        for r, (iid, name, amt) in enumerate(rows):
            key = cats.get(iid)
            ci = cat_info(key)
            ic = QTableWidgetItem()
            ic.setFlags(Qt.ItemFlag.ItemIsEnabled)
            ic.setIcon(QIcon(chip_pixmap(ci.icon, ci.color, 28)))
            nm = QTableWidgetItem(name)
            nm.setData(Qt.ItemDataRole.UserRole, iid)
            am = QTableWidgetItem(str(num(amt)).replace(".", ","))
            am.setTextAlignment(ALIGN_R)
            table.setItem(r, 0, ic)
            table.setItem(r, 1, nm)
            table.setItem(r, 3, am)
            cb = make_cat_combo(kind, key)
            cb.currentIndexChanged.connect(lambda _i, iid=iid, cb=cb, ic=ic: self.on_cat(iid, cb, ic))
            table.setCellWidget(r, 2, cb)
        table.blockSignals(False)

    def load_month(self):
        w = self.win
        md = w.db.month(w.year, w.month)
        self._loading = True
        self.lbl_month.setText(f"{MONTHS[w.month - 1]} {w.year}")
        self.ico.setPixmap(month_pixmap(w.month, 48))
        self.est.setValue(int(md["est"] or 0))
        self.real.setText("" if md["real"] is None else str(num(md["real"])).replace(".", ","))
        self._loading = False
        self.fill_items(self.t_exp, md["expenses"], "expense", md["cats"])
        self.fill_items(self.t_extra, md["extras"], "extra", md["cats"])
        self.update_totals()
        t = w.theme()
        self.b_copy.setIcon(icon("refresh", t["muted"]))
        self.b_delsel.setIcon(icon("trash", t["muted"]))
        self.b_rec.setIcon(icon("repeat", t["muted"]))
        self.b_tpl.setIcon(icon("layers", t["muted"]))
        self.b_pdf.setIcon(icon("pdf", t["text"]))

    def update_totals(self):
        w = self.win
        t = w.theme()
        md = w.db.month(w.year, w.month)
        c = calc_month(md, w.use_est)
        self.badge.setText(signed(c["saldo"]))
        self.badge.setStyleSheet(f"background:{t['ok'] if c['saldo'] >= 0 else t['danger']};")
        self.lbl_income.setText(f"Celkem příjmy: {fmt(c['income'])}" + ("  (počítám odhad)" if c["estimated"] else ""))
        self.lbl_exp.setText(f"Celkem výdaje: {fmt(c['exp'])}")
        self.ie.set_data(c["income"], c["exp"], c["estimated"])
        exp = {}
        for iid, _, a in md["expenses"]:
            exp[md["cats"][iid]] = exp.get(md["cats"][iid], 0) + a
        self.ov_exp.set_data(sorted(exp.items(), key=lambda x: -x[1]), "expense")

    def after_change(self):
        self.update_totals()
        self.refresh_list()
        self.win.prehled.refresh()
        self.win.sync_undo()

    # --- editace
    def on_est(self, v):
        if self._loading:
            return
        self.win.db.set_est(self.win.year, self.win.month, v)
        self.after_change()

    def on_real(self):
        if self._loading:
            return
        txt = self.real.text().strip()
        v = parse_amount(txt) if txt else None
        if txt and v is None:
            self.win.toast("Skutečný příjem musí být číslo.")
            self.load_month()
            return
        if v == self.win.db.month(self.win.year, self.win.month)["real"]:
            return
        self.win.db.set_real(self.win.year, self.win.month, v)
        self.after_change()

    def on_cat(self, iid, cb, ic_item):
        key = cb.currentData()
        self.win.db.set_category(iid, key)
        ci = cat_info(key)
        ic_item.setIcon(QIcon(chip_pixmap(ci.icon, ci.color, 28)))
        self.after_change()

    def on_cell(self, kind, table, r, c):
        if c not in (1, 3):
            return
        it = table.item(r, 1)
        if it is None:
            return
        iid = it.data(Qt.ItemDataRole.UserRole)
        if c == 1:
            self.win.db.update_item(iid, name=it.text().strip() or "?")
            self.sync_row(kind, table, r, iid)
        else:
            v = parse_amount(table.item(r, 3).text())
            if v is None:
                self.win.toast("Částka musí být číslo.")
                self.load_month()
                return
            self.win.db.update_item(iid, amount=v)
            self.sync_row(kind, table, r, iid)
        self.after_change()

    def sync_row(self, kind, table, r, iid):
        """Po úpravě srovná řádek s databází: název, částku a kategorii odhadnutou z nového názvu."""
        md = self.win.db.month(self.win.year, self.win.month)
        rec = next((x for x in md["expenses" if kind == "expense" else "extras"] if x[0] == iid), None)
        if not rec:
            return
        ci = cat_info(md["cats"][iid])
        cb = table.cellWidget(r, 2)
        table.blockSignals(True)
        cb.blockSignals(True)
        table.item(r, 1).setText(rec[1])
        table.item(r, 3).setText(str(num(rec[2])).replace(".", ","))
        table.item(r, 0).setIcon(QIcon(chip_pixmap(ci.icon, ci.color, 28)))
        set_cat(cb, md["cats"][iid])
        cb.blockSignals(False)
        table.blockSignals(False)

    def add(self, kind):
        n, cb, a = (self.ex_n, self.ex_c, self.ex_a) if kind == "expense" else (self.ex_name, self.ex_cat, self.ex_amt)
        name, amt = n.text().strip(), parse_amount(a.text())
        if not name or amt is None:
            self.win.toast("Vyplň položku i částku!")
            return
        key = cb.currentData()
        self.win.db.add_item(self.win.year, self.win.month, kind, name, amt, None if key == cat_detect(kind, name) else key)
        n.clear()
        a.clear()
        n.setFocus()
        self.load_month()
        self.after_change()

    def delete_selected(self, tables=None):
        """Klávesa Delete maže jen v tabulce, kde se zmáčkla; tlačítko ve všech výběrech."""
        ids = []
        for tb in tables or (self.t_exp, self.t_extra):
            rows = sorted({i.row() for i in tb.selectedItems()})
            ids += [tb.item(r, 1).data(Qt.ItemDataRole.UserRole) for r in rows]
        if not ids:
            self.win.toast("Nejdřív vyber řádky k smazání.")
            return
        if len(ids) > 1 and QMessageBox.question(
                self, "Smazat", f"Opravdu smazat {len(ids)} položek?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self.win.db.delete_items(ids)
        self.load_month()
        self.after_change()

    def fill_tpl_menu(self):
        m = self.tpl_menu
        m.clear()
        tpls = self.win.db.templates()
        for tp in tpls:
            m.addAction(f"Použít „{tp['name']}“ na tento měsíc", lambda tp=tp: self.use_template(tp))
        if tpls:
            m.addSeparator()
        m.addAction("Uložit tento měsíc jako šablonu…", lambda: self.win.opakovane.tpl.save_current())

    def use_template(self, tp):
        w = self.win
        w.db.apply_template(tp["id"], w.year, [w.month], replace=False, with_est=True)
        w.toast(f"Šablona „{tp['name']}“ vložena do měsíce {MONTHS[w.month - 1].lower()} (Ctrl+Z vrátí).")
        w.refresh_all()

    def copy_prev(self):
        w = self.win
        y, m = (w.year, w.month - 1) if w.month > 1 else (w.year - 1, 12)
        if y not in w.db.years():
            w.toast("Minulý měsíc neexistuje.")
            return
        n = w.db.copy_month_from(y, m, w.year, w.month)
        w.toast(f"Zkopírováno {n} položek." if n else "V minulém měsíci nejsou žádné výdaje.")
        self.load_month()
        self.after_change()


# ====================================================================== stránka: Hromadné zadání
class HromadnePage(ResponsivePage):
    def __init__(self, win):
        super().__init__()
        self.win = win
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(14)
        self.lay = lay
        hdr, self.title, self.sub = page_header("Hromadné zadání", "Napiš nebo vlož víc výdajů najednou a přidej je do vybraných měsíců.")
        lay.addLayout(hdr)

        row = QHBoxLayout()
        row.setSpacing(14)
        self.row = row
        pl, ll = make_panel()
        ll.addWidget(section("Položky"))
        self.text = QPlainTextEdit()
        self.text.setMinimumHeight(150)
        self.text.setPlaceholderText(
            "benzin 4500, jídlo 3000\nnájem 12000\n+ prémie 5000     (plus na začátku = mimořádný příjem)\n\n"
            "Jde vložit i z Excelu: položka ⇥ částka.\nOddělovač: nový řádek, čárka nebo středník.")
        self.text.textChanged.connect(self.preview)
        ll.addWidget(self.text, 1)
        self.info = QLabel("")
        self.info.setObjectName("hint")
        self.info.setWordWrap(True)
        ll.addWidget(self.info)
        row.addWidget(pl, 3)

        pr, lr = make_panel()
        lr.addWidget(section("Do měsíců"))
        grid = QGridLayout()
        self.checks = []
        self.touched = False  # dokud si měsíce nevybereš sám, drží se otevřeného měsíce
        for i, m in enumerate(MONTHS):
            cb = QCheckBox(m)
            cb.toggled.connect(self.preview)
            cb.clicked.connect(lambda _=False: setattr(self, "touched", True))
            self.checks.append(cb)
            grid.addWidget(cb, i // 2, i % 2)
        lr.addLayout(grid)
        quick = QHBoxLayout()
        for label, fn in (("Všechny", lambda: self.set_months(range(1, 13))),
                          ("Žádný", lambda: self.set_months([])),
                          ("Od vybraného", lambda: self.set_months(range(self.win.month, 13)))):
            b = QPushButton(label)
            b.setObjectName("tool")
            b.clicked.connect(lambda _=False, fn=fn: (setattr(self, "touched", True), fn()))
            quick.addWidget(b)
        lr.addLayout(quick)
        lr.addStretch(1)
        self.btn = QPushButton("  Přidat do rozpočtu")
        self.btn.setObjectName("primary")
        self.btn.clicked.connect(self.apply)
        lr.addWidget(self.btn)
        row.addWidget(pr, 2)
        lay.addLayout(row, 1)

        pp, lp = make_panel()
        lp.addWidget(section("Náhled"))
        self.table = make_table(["Položka", "Kategorie", "Částka"], 130)
        self.table.setColumnWidth(1, 230)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.table.setFixedHeight(190)
        lp.addWidget(self.table)
        lay.addWidget(pp)

    def on_mode(self, mode):
        set_margins(self.lay, mode)
        self.row.setDirection(QBoxLayout.Direction.TopToBottom if mode == "narrow" else QBoxLayout.Direction.LeftToRight)

    def set_months(self, months):
        months = set(months)
        for i, cb in enumerate(self.checks):
            cb.blockSignals(True)
            cb.setChecked((i + 1) in months)
            cb.blockSignals(False)
        self.preview()

    def refresh(self):
        self.sub.setText(f"Rok {self.win.year}: napiš nebo vlož víc výdajů najednou a přidej je do vybraných měsíců.")
        self.btn.setIcon(icon("plus", "#ffffff"))
        if not self.touched:
            self.set_months([self.win.month])
        self.preview()

    def months(self):
        return [i + 1 for i, cb in enumerate(self.checks) if cb.isChecked()]

    def preview(self):
        t = self.win.theme()
        rows, bad = parse_bulk(self.text.toPlainText())
        tb = self.table
        tb.setRowCount(len(rows))
        for r, (k, n, a) in enumerate(rows):
            tb.setItem(r, 0, ro_item(n))
            ci = cat_info(cat_detect(k, n))
            it = ro_item(("Příjem · " if k == "extra" else "") + ci.label, color=t["ok"] if k == "extra" else None)
            it.setIcon(QIcon(chip_pixmap(ci.icon, ci.color, 22)))
            tb.setItem(r, 1, it)
            tb.setItem(r, 2, ro_item(fmt(a), ALIGN_R))
        ms = self.months()
        txt = f"{len(rows)} položek × {len(ms)} měsíců = {len(rows) * len(ms)} záznamů v roce {self.win.year}."
        if bad:
            txt += f"  Nerozpoznáno ({len(bad)}): " + "; ".join(bad[:4]) + (" …" if len(bad) > 4 else "")
        self.info.setText(txt)

    def apply(self):
        rows, bad = parse_bulk(self.text.toPlainText())
        ms = self.months()
        if not rows:
            self.win.toast("Není co přidat – napiš aspoň jednu položku s částkou.")
            return
        if not ms:
            self.win.toast("Vyber aspoň jeden měsíc.")
            return
        if bad and QMessageBox.question(
                self, "Nerozpoznané řádky", f"{len(bad)} řádků nemá částku a přeskočí se:\n\n" + "\n".join(bad[:6]) + "\n\nPřidat zbytek?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        n = self.win.db.add_many(self.win.year, ms, rows)
        self.text.clear()
        self.win.toast(f"Přidáno {n} záznamů." + (f" Přeskočeno {len(bad)} řádků." if bad else ""))
        self.win.refresh_all()


# ====================================================================== opakované platby, šablony, hledání
class AddYearDialog(QDialog):
    """Nový rok: prázdný, nebo předvyplněný průměrem z minulých let; volitelně s opakovanými platbami."""

    def __init__(self, win, default_year):
        super().__init__(win)
        self.setWindowTitle("Přidat rok")
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(12)
        row = QHBoxLayout()
        row.addWidget(QLabel("Rok"))
        self.year = QSpinBox()
        self.year.setRange(1990, 2100)
        self.year.setValue(default_year)
        row.addWidget(self.year)
        row.addStretch(1)
        lay.addLayout(row)
        self.predict = QCheckBox("Předvyplnit podle průměru z předchozích let (predikce)")
        self.predict.setChecked(False)
        hint = QLabel("Bez zaškrtnutí vznikne prázdný rok – 12 měsíců bez položek, které si naplníš sám, ze šablony nebo opakovanými platbami.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        n_rules = sum(1 for r in win.db.recurring_list() if r["active"])
        self.rec = QCheckBox(f"Rovnou vložit opakované platby ({n_rules} aktivních)")
        self.rec.setEnabled(n_rules > 0)
        self.rec.setChecked(n_rules > 0)
        lay.addWidget(self.predict)
        lay.addWidget(hint)
        lay.addWidget(self.rec)
        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = QPushButton("Zrušit")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Vytvořit rok")
        ok.setObjectName("primary")
        ok.clicked.connect(self.accept)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        lay.addLayout(btns)


class MonthsDialog(QDialog):
    """Výběr měsíců (a možností) pro použití šablony."""

    def __init__(self, parent, title, text, default_month, ask_options=False):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(12)
        lbl = QLabel(text)
        lbl.setWordWrap(True)
        lay.addWidget(lbl)
        grid = QGridLayout()
        self.checks = []
        for i, m in enumerate(MONTHS):
            cb = QCheckBox(m)
            cb.setChecked(i + 1 == default_month)
            grid.addWidget(cb, i // 3, i % 3)
            self.checks.append(cb)
        lay.addLayout(grid)
        quick = QHBoxLayout()
        for label, fn in (("Všechny", lambda: self._set(range(1, 13))), ("Žádný", lambda: self._set([])),
                          ("Od vybraného", lambda: self._set(range(self._first() or 1, 13)))):
            b = QPushButton(label)
            b.setObjectName("tool")
            b.clicked.connect(fn)
            quick.addWidget(b)
        quick.addStretch(1)
        lay.addLayout(quick)
        self.replace = self.with_est = None
        if ask_options:
            self.replace = QCheckBox("Nahradit stávající položky měsíce (jinak se přidají; jde vrátit zpět)")
            self.with_est = QCheckBox("Nastavit i odhadovaný příjem (jen u měsíců, kde je 0)")
            self.with_est.setChecked(True)
            lay.addWidget(self.replace)
            lay.addWidget(self.with_est)
        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = QPushButton("Zrušit")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Použít")
        ok.setObjectName("primary")
        ok.clicked.connect(self.accept)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        lay.addLayout(btns)

    def _first(self):
        ms = self.months()
        return ms[0] if ms else None

    def _set(self, months):
        months = set(months)
        for i, cb in enumerate(self.checks):
            cb.setChecked((i + 1) in months)

    def months(self):
        return [i + 1 for i, cb in enumerate(self.checks) if cb.isChecked()]


class RecurringDialog(QDialog):
    """Přidání / úprava opakované platby."""

    def __init__(self, win, rule=None):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Opakovaná platba" if rule else "Nová opakovaná platba")
        self.setMinimumWidth(480)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(12)
        form = QFormLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)
        self.kind = QComboBox()
        self.kind.addItem("Výdaj", "expense")
        self.kind.addItem("Mimořádný příjem", "extra")
        self.name = QLineEdit()
        self.name.setPlaceholderText("např. Netflix, Nájem, Pojištění")
        self.cat = QComboBox()
        self.cat.setIconSize(QSize(22, 22))
        self.amount = QLineEdit()
        self.amount.setPlaceholderText("Částka v Kč")
        self.every = QComboBox()
        for k, v in DB.EVERY.items():
            self.every.addItem(v, k)
        self.sm = QComboBox()
        for i, m in enumerate(MONTHS):
            self.sm.addItem(m, i + 1)
        self.sy = QSpinBox()
        self.sy.setRange(1990, 2100)
        srow = QHBoxLayout()
        srow.addWidget(self.sm, 1)
        srow.addWidget(self.sy)
        self.has_end = QCheckBox("Platí jen do")
        self.em = QComboBox()
        for i, m in enumerate(MONTHS):
            self.em.addItem(m, i + 1)
        self.ey = QSpinBox()
        self.ey.setRange(1990, 2100)
        erow = QHBoxLayout()
        erow.addWidget(self.has_end)
        erow.addWidget(self.em, 1)
        erow.addWidget(self.ey)
        self.active = QCheckBox("Aktivní")
        self.active.setChecked(True)
        form.addRow("Typ", self.kind)
        form.addRow("Název", self.name)
        form.addRow("Kategorie", self.cat)
        form.addRow("Částka", self.amount)
        form.addRow("Opakování", self.every)
        form.addRow("Od", srow)
        form.addRow("", erow)
        form.addRow("", self.active)
        lay.addLayout(form)
        self.err = QLabel("")
        self.err.setObjectName("hint")
        self.err.setStyleSheet(f"color:{win.theme()['danger']};")
        lay.addWidget(self.err)
        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = QPushButton("Zrušit")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Uložit")
        ok.setObjectName("primary")
        ok.clicked.connect(self._ok)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        lay.addLayout(btns)

        now = datetime.now()
        self.sy.setValue(win.year)
        self.sm.setCurrentIndex(win.month - 1)
        self.ey.setValue(win.year)
        self.em.setCurrentIndex(11)
        self.fill_cats(cat_detect("expense", ""))
        if rule:
            self.kind.setCurrentIndex(max(0, self.kind.findData(rule["kind"])))
            self.fill_cats(rule["category"] or cat_detect(rule["kind"], rule["name"]))
            self.name.setText(rule["name"])
            self.amount.setText(str(num(rule["amount"])).replace(".", ","))
            self.every.setCurrentIndex(max(0, self.every.findData(rule["every"])))
            self.sy.setValue(rule["sy"])
            self.sm.setCurrentIndex(rule["sm"] - 1)
            if rule["ey"]:
                self.has_end.setChecked(True)
                self.ey.setValue(rule["ey"])
                self.em.setCurrentIndex((rule["em"] or 12) - 1)
            self.active.setChecked(bool(rule["active"]))
        else:
            self.ey.setValue(max(win.year, now.year))
        self.manual_cat = bool(rule and rule["category"])
        self.cat.activated.connect(lambda _i: setattr(self, "manual_cat", True))
        self.kind.currentIndexChanged.connect(lambda _i: setattr(self, "manual_cat", False))
        self.kind.currentIndexChanged.connect(lambda _i: self.fill_cats(cat_detect(self.kind.currentData(), self.name.text())))
        self.name.textChanged.connect(self.auto_cat)
        self.has_end.toggled.connect(self.sync_end)
        self.sync_end()

    def fill_cats(self, key):
        kind = self.kind.currentData()
        self.cat.clear()
        for c in cat_list(kind):
            self.cat.addItem(QIcon(chip_pixmap(c.icon, c.color, 22)), c.label, c.key)
        set_cat(self.cat, key)

    def auto_cat(self, txt):
        if not self.manual_cat:
            set_cat(self.cat, cat_detect(self.kind.currentData(), txt))

    def sync_end(self):
        on = self.has_end.isChecked()
        self.em.setEnabled(on)
        self.ey.setEnabled(on)

    def _ok(self):
        name, amt = self.name.text().strip(), parse_amount(self.amount.text())
        if not name:
            self.err.setText("Vyplň název.")
        elif amt is None or amt <= 0:
            self.err.setText("Částka musí být kladné číslo.")
        elif self.has_end.isChecked() and (self.ey.value(), self.em.currentData()) < (self.sy.value(), self.sm.currentData()):
            self.err.setText("Konec nesmí být před začátkem.")
        else:
            self.accept()

    def values(self):
        kind, name = self.kind.currentData(), self.name.text().strip()
        key = self.cat.currentData()
        end = self.has_end.isChecked()
        return dict(kind=kind, name=name, amount=parse_amount(self.amount.text()), category=None if key == cat_detect(kind, name) else key,
                    every=self.every.currentData(), sy=self.sy.value(), sm=self.sm.currentData(),
                    ey=self.ey.value() if end else None, em=self.em.currentData() if end else None, active=1 if self.active.isChecked() else 0)


class RecurringTab(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 14, 0, 0)
        lay.setSpacing(12)
        bar = QHBoxLayout()
        self.bar = bar
        left_btns, right_btns = QHBoxLayout(), QHBoxLayout()
        self.b_add = QPushButton("  Nová platba")
        self.b_add.setObjectName("primary")
        self.b_add.clicked.connect(lambda _=False: self.add())
        self.b_edit = QPushButton("  Upravit")
        self.b_edit.clicked.connect(lambda _=False: self.edit())
        self.b_del = QPushButton("  Smazat")
        self.b_del.clicked.connect(lambda _=False: self.delete())
        self.b_month = QPushButton("")
        self.b_month.clicked.connect(lambda _=False: self.apply_month())
        self.b_year = QPushButton("")
        self.b_year.clicked.connect(lambda _=False: self.apply_year())
        for b in (self.b_add, self.b_edit, self.b_del):
            left_btns.addWidget(b)
        right_btns.addWidget(self.b_month)
        right_btns.addWidget(self.b_year)
        bar.addLayout(left_btns)
        bar.addStretch(1)
        bar.addLayout(right_btns)
        lay.addLayout(bar)
        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(["", "Položka", "Kategorie", "Částka", "Opakování", "Od", "Do", "Aktivní"])
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(40)
        self.table.setIconSize(QSize(28, 28))
        hh = self.table.horizontalHeader()
        hh.setFixedHeight(36)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for c, wd in ((0, 50), (2, 190), (3, 110), (4, 130), (5, 120), (6, 120), (7, 70)):
            hh.setSectionResizeMode(c, QHeaderView.ResizeMode.Fixed)
            self.table.setColumnWidth(c, wd)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.cellDoubleClicked.connect(lambda r, c: self.edit())
        self.table.itemChanged.connect(self.on_item)
        lay.addWidget(self.table, 1)
        self.info = QLabel("")
        self.info.setObjectName("hint")
        self.info.setWordWrap(True)
        lay.addWidget(self.info)

    def set_mode(self, mode):
        self.bar.setDirection(QBoxLayout.Direction.TopToBottom if mode == "narrow" else QBoxLayout.Direction.LeftToRight)
        for c in (2, 5, 6):
            self.table.setColumnHidden(c, (mode == "narrow") or (mode == "mid" and c == 6))

    def refresh(self):
        w = self.win
        t = w.theme()
        rules = w.db.recurring_list()
        self.rules = {r["id"]: r for r in rules}
        tb = self.table
        tb.blockSignals(True)
        tb.clearContents()
        tb.setRowCount(len(rules))
        for r, rule in enumerate(rules):
            key = rule["category"] or cat_detect(rule["kind"], rule["name"])
            ci = cat_info(key)
            ic = QTableWidgetItem()
            ic.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            ic.setIcon(QIcon(chip_pixmap(ci.icon, ci.color, 28)))
            nm = ro_item(rule["name"] + ("  (mimořádný příjem)" if rule["kind"] == "extra" else ""), bold=True)
            nm.setData(Qt.ItemDataRole.UserRole, rule["id"])
            end = f"{MONTHS[(rule['em'] or 12) - 1][:3]} {rule['ey']}" if rule["ey"] else "bez konce"
            act = QTableWidgetItem()
            act.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsSelectable)
            act.setCheckState(Qt.CheckState.Checked if rule["active"] else Qt.CheckState.Unchecked)
            dim = None if rule["active"] else t["muted"]
            tb.setItem(r, 0, ic)
            tb.setItem(r, 1, nm)
            tb.setItem(r, 2, ro_item(ci.label, color=t["muted"]))
            tb.setItem(r, 3, ro_item(fmt(rule["amount"]), ALIGN_R, dim, True))
            tb.setItem(r, 4, ro_item(DB.EVERY.get(rule["every"], f"každých {rule['every']} měs.")))
            tb.setItem(r, 5, ro_item(f"{MONTHS[rule['sm'] - 1][:3]} {rule['sy']}"))
            tb.setItem(r, 6, ro_item(end))
            tb.setItem(r, 7, act)
        tb.blockSignals(False)
        monthly = sum(x["amount"] / x["every"] for x in rules if x["active"] and x["kind"] == "expense")
        self.info.setText("Pravidlo vloží platbu do měsíců podle opakování. Co už v měsíci je, se podruhé nepřidá. "
                          f"Aktivní opakované výdaje vycházejí průměrně na {fmt(monthly)} měsíčně.")
        self.b_month.setText(f"  Vložit do měsíce {MONTHS[w.month - 1].lower()}")
        self.b_year.setText(f"  Doplnit celý rok {w.year}")
        for b, ic in ((self.b_add, "plus"), (self.b_edit, "settings"), (self.b_del, "trash"), (self.b_month, "refresh"), (self.b_year, "calendar")):
            b.setIcon(icon(ic, "#ffffff" if b is self.b_add else t["text"]))

    def current_id(self):
        r = self.table.currentRow()
        it = self.table.item(r, 1) if r >= 0 else None
        return it.data(Qt.ItemDataRole.UserRole) if it else None

    def on_item(self, item):
        if item.column() != 7:
            return
        rid = self.table.item(item.row(), 1).data(Qt.ItemDataRole.UserRole)
        self.win.db.update_recurring(rid, active=1 if item.checkState() == Qt.CheckState.Checked else 0)
        self.refresh()

    def add(self):
        dlg = RecurringDialog(self.win)
        if dlg.exec():
            self.win.db.add_recurring(**dlg.values())
            self.refresh()

    def edit(self):
        rid = self.current_id()
        if rid is None:
            self.win.toast("Vyber pravidlo k úpravě.")
            return
        dlg = RecurringDialog(self.win, self.rules[rid])
        if dlg.exec():
            self.win.db.update_recurring(rid, **dlg.values())
            self.refresh()

    def delete(self):
        rid = self.current_id()
        if rid is None:
            self.win.toast("Vyber pravidlo ke smazání.")
            return
        if QMessageBox.question(self, "Smazat pravidlo", f"Smazat opakovanou platbu „{self.rules[rid]['name']}“?\n"
                                "Už vložené položky v měsících zůstanou.",
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            self.win.db.delete_recurring(rid)
            self.refresh()

    def _apply(self, months, label):
        w = self.win
        added, skipped = w.db.apply_recurring(w.year, months)
        w.toast(f"{label}: vloženo {added} položek" + (f", {skipped} už tam bylo." if skipped else "."))
        w.refresh_all()

    def apply_month(self):
        self._apply([self.win.month], MONTHS[self.win.month - 1])

    def apply_year(self):
        self._apply(list(range(1, 13)), f"Rok {self.win.year}")


class TemplatesTab(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 14, 0, 0)
        lay.setSpacing(16)
        self.lay = lay
        left = QVBoxLayout()
        self.b_save = QPushButton("")
        self.b_save.setObjectName("primary")
        self.b_save.clicked.connect(lambda _=False: self.save_current())
        left.addWidget(self.b_save)
        self.list = QListWidget()
        self.list.setFixedWidth(280)
        self.list.currentRowChanged.connect(self.show_items)
        left.addWidget(self.list, 1)
        lay.addLayout(left)
        right = QVBoxLayout()
        self.title = QLabel("")
        self.title.setObjectName("H3")
        self.sub = QLabel("")
        self.sub.setObjectName("hint")
        right.addWidget(self.title)
        right.addWidget(self.sub)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["", "Položka", "Kategorie", "Částka"])
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(38)
        self.table.setIconSize(QSize(26, 26))
        hh = self.table.horizontalHeader()
        hh.setFixedHeight(36)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for c, wd in ((0, 50), (2, 200), (3, 120)):
            hh.setSectionResizeMode(c, QHeaderView.ResizeMode.Fixed)
            self.table.setColumnWidth(c, wd)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        right.addWidget(self.table, 1)
        row = QHBoxLayout()
        self.b_apply = QPushButton("  Použít na měsíce…")
        self.b_apply.setObjectName("primary")
        self.b_apply.clicked.connect(lambda _=False: self.apply())
        self.b_del = QPushButton("  Smazat šablonu")
        self.b_del.clicked.connect(self.delete)
        row.addWidget(self.b_apply)
        row.addStretch(1)
        row.addWidget(self.b_del)
        right.addLayout(row)
        lay.addLayout(right, 1)

    def set_mode(self, mode):
        narrow = mode == "narrow"
        self.lay.setDirection(QBoxLayout.Direction.TopToBottom if narrow else QBoxLayout.Direction.LeftToRight)
        if narrow:
            self.list.setMinimumWidth(0)
            self.list.setMaximumWidth(16777215)
            self.list.setFixedHeight(140)
        else:
            self.list.setMinimumHeight(0)
            self.list.setMaximumHeight(16777215)
            self.list.setFixedWidth(280)

    def refresh(self):
        w = self.win
        t = w.theme()
        self.tpls = w.db.templates()
        self.b_save.setText(f"  Uložit {MONTHS[w.month - 1].lower()} {w.year} jako šablonu…")
        self.b_save.setIcon(icon("plus", "#ffffff"))
        self.b_apply.setIcon(icon("check", "#ffffff"))
        self.b_del.setIcon(icon("trash", t["danger"]))
        self.list.blockSignals(True)
        cur = self.list.currentRow()
        self.list.clear()
        for tp in self.tpls:
            it = QListWidgetItem(f"{tp['name']}\n{tp['count']} položek" + (f" · příjem {fmt(tp['est'])}" if tp["est"] else ""))
            it.setSizeHint(QSize(0, 52))
            self.list.addItem(it)
        self.list.blockSignals(False)
        if self.tpls:
            self.list.setCurrentRow(min(max(cur, 0), len(self.tpls) - 1))
        self.show_items(self.list.currentRow())

    def current(self):
        r = self.list.currentRow()
        return self.tpls[r] if 0 <= r < len(self.tpls) else None

    def show_items(self, _row):
        tp = self.current()
        tb = self.table
        t = self.win.theme()
        for b in (self.b_apply, self.b_del):
            b.setEnabled(tp is not None)
        if not tp:
            self.title.setText("Zatím žádné šablony")
            self.sub.setText("Otevři měsíc, který chceš opakovat, a ulož ho jako šablonu. Pak ho jedním klikem použiješ na další měsíce.")
            tb.setRowCount(0)
            return
        items = self.win.db.template_items(tp["id"])
        self.title.setText(tp["name"])
        self.sub.setText(f"{len(items)} položek" + (f" · odhadovaný příjem {fmt(tp['est'])}" if tp["est"] else ""))
        tb.setRowCount(len(items))
        for r, (kind, name, amt, key) in enumerate(items):
            ci = cat_info(key or cat_detect(kind, name))
            ic = QTableWidgetItem()
            ic.setFlags(Qt.ItemFlag.ItemIsEnabled)
            ic.setIcon(QIcon(chip_pixmap(ci.icon, ci.color, 26)))
            tb.setItem(r, 0, ic)
            tb.setItem(r, 1, ro_item(name + ("  (příjem)" if kind == "extra" else ""), color=t["ok"] if kind == "extra" else None))
            tb.setItem(r, 2, ro_item(ci.label, color=t["muted"]))
            tb.setItem(r, 3, ro_item(fmt(amt), ALIGN_R, bold=True))

    def save_current(self):
        w = self.win
        name, ok = QInputDialog.getText(self, "Nová šablona", "Název šablony:", text=f"{MONTHS[w.month - 1]} {w.year}")
        name = name.strip()
        if not ok or not name:
            return
        if any(t["name"] == name for t in w.db.templates()) and QMessageBox.question(
                self, "Šablona existuje", f"Šablona „{name}“ už existuje. Přepsat?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        _, n = w.db.save_template(name, w.year, w.month)
        w.toast(f"Šablona „{name}“ uložena ({n} položek).")
        self.refresh()

    def apply(self, tp=None, months=None):
        tp = tp or self.current()
        if not tp:
            return
        w = self.win
        dlg = MonthsDialog(self, f"Použít šablonu „{tp['name']}“",
                           f"Vyber měsíce roku {w.year}, do kterých se šablona vloží.", w.month, ask_options=True)
        if not dlg.exec():
            return
        ms = dlg.months()
        if not ms:
            w.toast("Nevybral jsi žádný měsíc.")
            return
        n = w.db.apply_template(tp["id"], w.year, ms, replace=dlg.replace.isChecked(), with_est=dlg.with_est.isChecked())
        w.toast(f"Šablona „{tp['name']}“: vloženo {n} položek do {len(ms)} měsíců (Ctrl+Z vrátí).")
        w.refresh_all()

    def delete(self):
        tp = self.current()
        if tp and QMessageBox.question(self, "Smazat šablonu", f"Smazat šablonu „{tp['name']}“?",
                                       QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            self.win.db.delete_template(tp["id"])
            self.refresh()


class OpakovanePage(ResponsivePage):
    def __init__(self, win):
        super().__init__()
        self.win = win
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(4)
        self.lay = lay
        hdr, self.title, self.sub = page_header("Opakované platby a šablony", "Platby, které se opakují, a hotové sady položek pro nové měsíce.")
        lay.addLayout(hdr)
        self.tabs = QTabWidget()
        self.rec = RecurringTab(win)
        self.tpl = TemplatesTab(win)
        self.tabs.addTab(self.rec, "Opakované platby")
        self.tabs.addTab(self.tpl, "Šablony měsíců")
        lay.addWidget(self.tabs, 1)

    def on_mode(self, mode):
        set_margins(self.lay, mode)
        self.rec.set_mode(mode)
        self.tpl.set_mode(mode)

    def refresh(self):
        self.rec.refresh()
        self.tpl.refresh()


class HledaniPage(ResponsivePage):
    def __init__(self, win):
        super().__init__()
        self.win = win
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(12)
        self.lay = lay
        hdr, _, _ = page_header("Hledání", "Najdi položku, kategorii nebo částku napříč všemi roky. Částku zkus třeba jako >1000 nebo =1200.")
        lay.addLayout(hdr)
        row = QGridLayout()
        row.setSpacing(8)
        self.row = row
        self.edit = QLineEdit()
        self.edit.setObjectName("search")
        self.edit.setPlaceholderText("Hledej… (benzin, auto, >5000)")
        self.edit.setClearButtonEnabled(True)
        self.edit.textChanged.connect(self.run)
        self.year_box = QComboBox()
        self.kind_box = QComboBox()
        self.kind_box.addItem("Výdaje i příjmy", None)
        self.kind_box.addItem("Jen výdaje", "expense")
        self.kind_box.addItem("Jen mimořádné příjmy", "extra")
        self.cat_box = QComboBox()
        self.cat_box.setIconSize(QSize(20, 20))
        for b in (self.year_box, self.kind_box, self.cat_box):
            b.setMinimumWidth(150)
            b.currentIndexChanged.connect(self.run)
        row.setColumnStretch(0, 1)
        regrid(row, [(self.edit, 0, 0, 1, 1), (self.year_box, 0, 1, 1, 1), (self.kind_box, 0, 2, 1, 1), (self.cat_box, 0, 3, 1, 1)])
        lay.addLayout(row)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["", "Měsíc", "Položka", "Kategorie", "Částka"])
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(38)
        self.table.setIconSize(QSize(26, 26))
        hh = self.table.horizontalHeader()
        hh.setFixedHeight(36)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        for c, wd in ((0, 50), (1, 170), (3, 210), (4, 130)):
            hh.setSectionResizeMode(c, QHeaderView.ResizeMode.Fixed)
            self.table.setColumnWidth(c, wd)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.cellDoubleClicked.connect(self.open_row)
        lay.addWidget(self.table, 1)
        self.info = QLabel("")
        self.info.setObjectName("hint")
        lay.addWidget(self.info)

    def refresh(self):
        w = self.win
        for box, fill in ((self.year_box, self._fill_years), (self.cat_box, self._fill_cats)):
            box.blockSignals(True)
            cur = box.currentData()
            box.clear()
            fill()
            box.setCurrentIndex(max(0, box.findData(cur)))
            box.blockSignals(False)
        self.run()

    def _fill_years(self):
        self.year_box.addItem("Všechny roky", None)
        for y in reversed(self.win.db.years()):
            self.year_box.addItem(str(y), y)

    def _fill_cats(self):
        self.cat_box.addItem("Všechny kategorie", None)
        for c in cat_list("expense") + cat_list("extra"):
            self.cat_box.addItem(QIcon(chip_pixmap(c.icon, c.color, 20)), c.label, c.key)

    def on_mode(self, mode):
        set_margins(self.lay, mode)
        if mode == "narrow":
            regrid(self.row, [(self.edit, 0, 0, 1, 3), (self.year_box, 1, 0, 1, 1), (self.kind_box, 1, 1, 1, 1), (self.cat_box, 1, 2, 1, 1)])
            for c in (0, 1, 2):
                self.row.setColumnStretch(c, 1)
            self.row.setColumnStretch(3, 0)
        else:
            regrid(self.row, [(self.edit, 0, 0, 1, 1), (self.year_box, 0, 1, 1, 1), (self.kind_box, 0, 2, 1, 1), (self.cat_box, 0, 3, 1, 1)])
            self.row.setColumnStretch(0, 1)
            for c in (1, 2, 3):
                self.row.setColumnStretch(c, 0)
        self.table.setColumnHidden(3, mode == "narrow")
        self.table.setColumnWidth(1, 170 if mode != "narrow" else 140)

    def focus_search(self):
        self.edit.setFocus()
        self.edit.selectAll()

    def run(self, *_):
        w = self.win
        t = w.theme()
        res = w.db.search(self.edit.text(), self.year_box.currentData(), self.kind_box.currentData(), self.cat_box.currentData(), limit=1000)
        tb = self.table
        tb.setRowCount(len(res))
        for r, x in enumerate(res):
            ci = cat_info(x["cat"])
            ic = QTableWidgetItem()
            ic.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            ic.setIcon(QIcon(chip_pixmap(ci.icon, ci.color, 26)))
            mi = ro_item(f"{MONTHS[x['month'] - 1]} {x['year']}")
            mi.setIcon(QIcon(month_pixmap(x["month"], 24)))
            mi.setData(Qt.ItemDataRole.UserRole, (x["year"], x["month"]))
            tb.setItem(r, 0, ic)
            tb.setItem(r, 1, mi)
            tb.setItem(r, 2, ro_item(x["name"] + ("  (příjem)" if x["kind"] == "extra" else ""), bold=True,
                                     color=t["ok"] if x["kind"] == "extra" else None))
            tb.setItem(r, 3, ro_item(ci.label, color=t["muted"]))
            tb.setItem(r, 4, ro_item(fmt(x["amount"]), ALIGN_R, bold=True))
        exp = sum(x["amount"] for x in res if x["kind"] == "expense")
        inc = sum(x["amount"] for x in res if x["kind"] == "extra")
        self.info.setText(f"{len(res)} výsledků" + (" (zobrazeno prvních 1000)" if len(res) >= 1000 else "") +
                          f"  ·  výdaje celkem {fmt(exp)}" + (f"  ·  mimořádné příjmy {fmt(inc)}" if inc else "") + "  ·  dvojklik otevře měsíc")

    def open_row(self, r, _c):
        it = self.table.item(r, 1)
        if it and it.data(Qt.ItemDataRole.UserRole):
            y, m = it.data(Qt.ItemDataRole.UserRole)
            self.win.open_month(m, y)


# ====================================================================== stránka: Tisk a PDF
def qt_png_provider(kind, *a):
    """Ikony pro PDF – stejné obrázky jako v aplikaci (kategorie, měsíce, logo)."""
    if kind == "chip":
        pm = chip_pixmap(a[0], a[1], 48)
    elif kind == "month":
        pm = month_pixmap(a[0], 64)
    else:
        pm = logo_pixmap(THEMES["mussel"], 64)
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    pm.save(buf, "PNG")
    return bytes(ba.data())


class ExportPage(ResponsivePage):
    def __init__(self, win):
        super().__init__()
        self.win = win
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(16)
        self.lay = lay
        hdr, self.title, self.sub = page_header("Tisk a PDF", "")
        lay.addLayout(hdr)

        cards = QGridLayout()
        cards.setSpacing(16)
        self.cards_grid = cards
        self.frames = []
        self.chips = []
        defs = (("calendar", "Měsíc", "Jedna strana A4: příjmy, výdaje, podíly kategorií a seznam položek s ikonami.", "month"),
                ("chart", "Rok na jednu stranu", "Souhrn roku: graf po měsících, výdaje podle kategorií a tabulka všech měsíců.", "year"),
                ("layers", "Celý rok", "Souhrn roku a za ním každý měsíc na vlastní straně (13 stran).", "full"))
        self.month_box = QComboBox()
        for m in range(1, 13):
            self.month_box.addItem(QIcon(month_pixmap(m, 22)), MONTHS[m - 1], m)
        self.month_box.setIconSize(QSize(22, 22))
        for ic, name, desc, mode in defs:
            fr = QFrame()
            fr.setObjectName("card")
            cl = QVBoxLayout(fr)
            cl.setContentsMargins(20, 20, 20, 20)
            cl.setSpacing(10)
            chip = QLabel()
            chip.setFixedSize(52, 52)
            self.chips.append((chip, ic))
            cl.addWidget(chip)
            t = QLabel(name)
            t.setObjectName("H3")
            t.setStyleSheet("font-size:16px;")
            cl.addWidget(t)
            d = QLabel(desc)
            d.setObjectName("hint")
            d.setWordWrap(True)
            cl.addWidget(d)
            if mode == "month":
                cl.addWidget(self.month_box)
            cl.addStretch(1)
            b = QPushButton("  Vytvořit PDF")
            b.setObjectName("primary")
            b.clicked.connect(lambda _=False, md=mode: self.run(md, self.month_box.currentData() if md == "month" else None))
            cl.addWidget(b)
            cards.addWidget(fr, 0, len(self.frames))
            cards.setColumnStretch(len(self.frames), 1)
            self.frames.append(fr)
            if mode == "month":
                self.btn_month = b
        lay.addLayout(cards)

        pn, pl = make_panel()
        pl.addWidget(section("Možnosti"))
        row = QHBoxLayout()
        row.addWidget(QLabel("Jméno v hlavičce"))
        self.owner = QLineEdit(win.db.get("pdf_owner", ""))
        self.owner.setPlaceholderText("např. Marek Chromý (volitelné)")
        self.owner.setMinimumWidth(320)
        row.addWidget(self.owner, 1)
        pl.addLayout(row)
        self.open_cb = QCheckBox("Po uložení otevřít PDF (odtud se dá rovnou vytisknout)")
        self.open_cb.setChecked(True)
        pl.addWidget(self.open_cb)
        self.hint = QLabel("")
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)
        pl.addWidget(self.hint)
        lay.addWidget(pn)
        lay.addStretch(1)

    def on_mode(self, mode):
        set_margins(self.lay, mode)
        cols = 1 if mode == "narrow" else 3
        regrid(self.cards_grid, [(fr, i // cols, i % cols, 1, 1) for i, fr in enumerate(self.frames)])
        for c in range(3):
            self.cards_grid.setColumnStretch(c, 1 if c < cols else 0)

    def refresh(self):
        w = self.win
        t = w.theme()
        self.sub.setText(f"Rok {w.year} · hezký výtisk A4 s hlavičkou, grafy a ikonami")
        for chip, ic in self.chips:
            chip.setPixmap(chip_pixmap(ic, t["accent"], 52))
        self.month_box.blockSignals(True)
        self.month_box.setCurrentIndex(w.month - 1)
        self.month_box.blockSignals(False)
        for b in self.findChildren(QPushButton, "primary"):
            b.setIcon(icon("pdf", "#ffffff"))
        est = "Měsíce bez skutečného příjmu se počítají s odhadem (Nastavení)." if w.use_est else "Měsíce bez skutečného příjmu se počítají jako 0 Kč (Nastavení)."
        self.hint.setText(est)

    def run(self, mode, month=None):
        w = self.win
        if mode == "month" and not month:
            month = w.month
        try:
            from pdf_export import export_pdf
        except ImportError:
            QMessageBox.critical(self, "Chybí balíček", "Pro export do PDF je potřeba reportlab:\n\npip install reportlab")
            return
        name = {"month": f"rozpocet_{w.year}-{(month or 1):02d}.pdf", "year": f"rozpocet_{w.year}.pdf",
                "full": f"rozpocet_{w.year}_cely.pdf"}[mode]
        folder = Path(w.db.get("pdf_dir", str(app_dir() / "pdf")))
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            folder = Path.home()
        path = save_path(self, "Uložit PDF", str(folder / name), "PDF (*.pdf)", ".pdf")
        if not path:
            return
        owner = self.owner.text().strip()
        w.db.set("pdf_owner", owner)
        try:
            pages = export_pdf(w.db, w.year, mode, path, qt_png_provider, month=month, owner=owner, use_est=w.use_est)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "Export do PDF selhal", str(e))
            return
        w.db.set("pdf_dir", str(Path(path).parent))
        w.toast(f"PDF uloženo ({pages} str.): {path}")
        if self.open_cb.isChecked():
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))


# ====================================================================== stránka: Nastavení
class NastaveniPage(ResponsivePage):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.rows = []
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        outer.addWidget(sc)
        body = QWidget()
        sc.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(14)
        self.lay = lay
        hdr, _, _ = page_header("Nastavení", "Vzhled, import a export dat, zálohy")
        lay.addLayout(hdr)

        # --- vzhled a výpočty
        p1, l1 = make_panel()
        l1.addWidget(section("Vzhled a výpočty"))
        self.theme_box = QComboBox()
        for k in THEME_ORDER:
            self.theme_box.addItem(THEMES[k]["label"], k)
        self.theme_box.setCurrentIndex(THEME_ORDER.index(win.theme_name))
        self.theme_box.currentIndexChanged.connect(lambda i: win.set_theme(self.theme_box.itemData(i)))
        l1.addLayout(self.row("Vzhled", "Stejné motivy jako ve Stahovači a Strážci.", self.theme_box))
        l1.addWidget(hline())
        self.use_est = QCheckBox("Počítat odhad")
        self.use_est.setChecked(win.use_est)
        self.use_est.toggled.connect(win.set_use_est)
        l1.addLayout(self.row("Měsíce bez skutečného příjmu",
                              "Původní HTML bral příjem 0 Kč, takže budoucí měsíce vycházely hluboko v mínusu. Tady se místo toho použije odhad.",
                              self.use_est))
        lay.addWidget(p1)

        # --- import / export
        p2, l2 = make_panel()
        l2.addWidget(section("Import a export dat"))
        l2.addLayout(self.row("Data ve formátu JSON", "Stejný formát jako původní HTML (budgetData). Import nahradí všechna data.",
                              self.buttons(("Exportovat", win.export_json), ("Importovat…", win.import_json))))
        l2.addWidget(hline())
        l2.addLayout(self.row("Tabulka pro Excel (CSV)", "Vybraný rok s kategoriemi, oddělovač ; (otevře se přímo v Excelu).",
                              self.buttons(("Exportovat rok", win.export_csv))))
        l2.addWidget(hline())
        l2.addLayout(self.row("Excel (.xlsx)", "Sešit Výdaje: list = rok, měsíce vedle sebe, pod nimi odhadované a skutečné příjmy. Vyžaduje balíček openpyxl.",
                              self.buttons(("Vybrat Excel…", win.import_xlsx))))
        l2.addWidget(hline())
        l2.addLayout(self.row("Původní HTML rozpočet", "Načte data z rozpocet_complete_final.html a nahradí současná.",
                              self.buttons(("Vybrat HTML…", win.import_html))))
        l2.addWidget(hline())
        l2.addLayout(self.row("Celá databáze (.db)", "Kopie souboru databáze – dá se přenést na jiný počítač.",
                              self.buttons(("Uložit kopii…", win.export_db))))
        lay.addWidget(p2)

        # --- zálohy
        p3, l3 = make_panel()
        l3.addWidget(section("Zálohy"))
        self.auto_cb = QCheckBox("Zálohovat při spuštění")
        self.auto_cb.setChecked(win.db.get("auto_backup", "1") == "1")
        self.auto_cb.toggled.connect(win.set_auto_backup)
        l3.addLayout(self.row("Automatická záloha", "Jednou denně při startu programu. Drží se posledních 40 záloh.", self.auto_cb))
        l3.addWidget(hline())
        l3.addLayout(self.row("Ruční záloha a obnova", "Před každou obnovou, importem nebo smazáním roku se automaticky vytvoří pojistná záloha.",
                              self.buttons(("Zálohovat teď", win.backup_now), ("Obnovit ze zálohy…", win.restore_backup))))
        l3.addWidget(hline())
        l3.addLayout(self.row("Složka se zálohami", "", self.buttons(("Otevřít", win.open_backup_dir), ("Změnit…", win.change_backup_dir))))
        self.lbl_db = QLabel("")
        self.lbl_db.setObjectName("hint")
        self.lbl_db.setWordWrap(True)
        self.lbl_db.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        l3.addWidget(self.lbl_db)
        lay.addWidget(p3)

        # --- o aplikaci
        p4, l4 = make_panel()
        l4.addWidget(section("O aplikaci"))
        self.lbl_about = QLabel("")
        self.lbl_about.setObjectName("hint")
        self.lbl_about.setWordWrap(True)
        l4.addWidget(self.lbl_about)
        lay.addWidget(p4)
        lay.addStretch(1)

    def row(self, title, desc, widget):
        h = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(2)
        a = QLabel(title)
        a.setObjectName("H3")
        col.addWidget(a)
        if desc:
            b = QLabel(desc)
            b.setObjectName("hint")
            b.setWordWrap(True)
            col.addWidget(b)
        h.addLayout(col, 1)
        h.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)
        self.rows.append(h)
        return h

    def on_mode(self, mode):
        set_margins(self.lay, mode)
        for h in self.rows:
            h.setDirection(QBoxLayout.Direction.TopToBottom if mode == "narrow" else QBoxLayout.Direction.LeftToRight)

    def buttons(self, *items):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        for text, fn in items:
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, f=fn: f())
            h.addWidget(b)
        h.addStretch(1)
        return w

    def refresh(self):
        db = self.win.db
        bk = db.backups()
        last = f"{bk[0].name}" if bk else "zatím žádná"
        self.lbl_db.setText(f"Databáze: {db.path}\nSložka záloh: {db.backup_dir()}\nPočet záloh: {len(bk)} · poslední: {last}")
        self.lbl_about.setText(f"Rozpočet {VERSION}\nQt {QT_VERSION_STR} · PyQt {PYQT_VERSION_STR} · Python {sys.version.split()[0]}\n"
                               f"Chyby se zapisují do: {app_dir() / 'chyby.log'}")


# ====================================================================== hlavní okno
class MainWindow(QMainWindow):
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.theme_name = db.get("theme", "mussel")
        if self.theme_name not in THEMES:
            self.theme_name = "dark"
        self.use_est = db.get("use_est", "1") == "1"
        self.month = datetime.now().month
        self.setWindowTitle("Rozpočet")
        scr = QApplication.primaryScreen()
        if scr:
            g = scr.availableGeometry()
            self.resize(min(1320, int(g.width() * 0.96)), min(840, int(g.height() * 0.94)))
        else:
            self.resize(1320, 840)
        self.setMinimumSize(620, 520)
        self._compact = None
        self.first_run()
        years = db.years()
        now = datetime.now().year
        self.year = now if now in years else max(years)

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(232)
        self.side = side
        sl = QVBoxLayout(side)
        self.side_lay = sl
        sl.setContentsMargins(14, 18, 14, 14)
        sl.setSpacing(6)
        brand = QHBoxLayout()
        brand.setSpacing(10)
        self.logo = QLabel()
        self.logo.setFixedSize(40, 40)
        brand.addWidget(self.logo)
        self.brand_box = QWidget()
        bcol = QVBoxLayout(self.brand_box)
        bcol.setContentsMargins(0, 0, 0, 0)
        bcol.setSpacing(0)
        b = QLabel("Rozpočet")
        b.setObjectName("brand")
        bs = QLabel("příjmy a výdaje")
        bs.setObjectName("brandsub")
        bcol.addWidget(b)
        bcol.addWidget(bs)
        brand.addWidget(self.brand_box, 1)
        sl.addLayout(brand)
        sl.addSpacing(12)
        self.year_lbl = section("Rok")
        sl.addWidget(self.year_lbl)
        self.year_box = QComboBox()
        self.year_box.currentIndexChanged.connect(self.on_year)
        sl.addWidget(self.year_box)
        sl.addSpacing(10)

        self.stack = QStackedWidget()
        self.prehled = PrehledPage(self)
        self.mesice = MesicePage(self)
        self.hromadne = HromadnePage(self)
        self.opakovane = OpakovanePage(self)
        self.hledani = HledaniPage(self)
        self.export = ExportPage(self)
        self.nastaveni = NastaveniPage(self)
        self.pages = [self.prehled, self.mesice, self.hromadne, self.opakovane, self.hledani, self.export, self.nastaveni]
        for pg in self.pages:
            # stránky bez vlastního posuvníku dostanou posuvník při malém okně
            self.stack.addWidget(scrollable(pg) if pg in (self.hromadne, self.opakovane, self.hledani, self.export) else pg)

        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.navs = []
        for i, (txt, ic) in enumerate((("Přehled", "chart"), ("Měsíce", "calendar"),
                                       ("Hromadné zadání", "bulk"), ("Opakované a šablony", "repeat"),
                                       ("Hledání", "search"), ("Tisk a PDF", "print"),
                                       ("Nastavení", "settings"))):
            nb = NavButton(txt, ic, self.theme)
            self.group.addButton(nb, i)
            sl.addWidget(nb)
            self.navs.append(nb)
            QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self, activated=lambda i=i: self.go(i))
        self.group.idClicked.connect(self.go)
        sl.addStretch(1)
        urow = QHBoxLayout()
        urow.setSpacing(6)
        self.b_undo = QPushButton(" Zpět")
        self.b_undo.setObjectName("tool")
        self.b_undo.clicked.connect(self.undo)
        self.b_redo = QPushButton(" Znovu")
        self.b_redo.setObjectName("tool")
        self.b_redo.clicked.connect(self.redo)
        urow.addWidget(self.b_undo)
        urow.addWidget(self.b_redo)
        self.urow = urow
        sl.addLayout(urow)
        QShortcut(QKeySequence("Ctrl+Z"), self, activated=self.undo)
        QShortcut(QKeySequence("Ctrl+Y"), self, activated=self.redo)
        QShortcut(QKeySequence("Ctrl+Shift+Z"), self, activated=self.redo)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self.go_search)
        ver = QLabel(f"verze {VERSION}")
        ver.setObjectName("brandsub")
        self.ver = ver
        sl.addWidget(ver)
        h.addWidget(side)
        h.addWidget(self.stack, 1)

        self.apply_theme()
        self.navs[0].setChecked(True)
        self.refresh_all()
        self._ready = True
        self.apply_sidebar(self.width() < 1100)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if getattr(self, "_ready", False):
            self.apply_sidebar(self.width() < 1100)

    def apply_sidebar(self, compact):
        """Úzké okno: boční panel se změní na lištu jen s ikonami."""
        if compact == self._compact:
            return
        self._compact = compact
        self.side.setFixedWidth(76 if compact else 232)
        self.side_lay.setContentsMargins(*((8, 14, 8, 10) if compact else (14, 18, 14, 14)))
        for wdg in (self.brand_box, self.year_lbl, self.ver):
            wdg.setVisible(not compact)
        self.year_box.setMaximumWidth(60 if compact else 16777215)
        self.year_box.setStyleSheet("QComboBox { padding: 6px 0px 6px 6px; } QComboBox::drop-down { width: 14px; }" if compact else "")
        for nb in self.navs:
            nb.set_compact(compact)
        self.urow.setDirection(QBoxLayout.Direction.TopToBottom if compact else QBoxLayout.Direction.LeftToRight)
        self.b_undo.setText("" if compact else " Zpět")
        self.b_redo.setText("" if compact else " Znovu")

    # --- společné
    def theme(self):
        return THEMES[self.theme_name]

    def toast(self, msg):
        self.statusBar().showMessage(msg, 6000)

    def apply_theme(self):
        QApplication.instance().setStyleSheet(stylesheet(self.theme()))
        self.logo.setPixmap(logo_pixmap(self.theme()))
        for nb in self.navs:
            nb.restyle()

    def set_theme(self, name):
        self.theme_name = name
        self.db.set("theme", name)
        self.apply_theme()
        self.refresh_all()

    def set_use_est(self, on):
        self.use_est = bool(on)
        self.db.set("use_est", "1" if on else "0")
        self.refresh_all()

    def go(self, i):
        self.stack.setCurrentIndex(i)
        self.navs[i].setChecked(True)
        self.pages[i].refresh()

    def open_month(self, m, year=None):
        if year:
            self.year = year
        self.month = m
        try:
            self.refresh_all()
        finally:
            self.go(1)

    def go_search(self):
        self.go(4)
        self.hledani.focus_search()

    # --- zpět / znovu
    def sync_undo(self):
        t = self.theme()
        ul, rl = self.db.undo_label(), self.db.redo_label()
        self.b_undo.setEnabled(bool(ul))
        self.b_redo.setEnabled(bool(rl))
        self.b_undo.setToolTip(f"Zpět: {ul} (Ctrl+Z)" if ul else "Není co vracet")
        self.b_redo.setToolTip(f"Znovu: {rl} (Ctrl+Y)" if rl else "Není co opakovat")
        self.b_undo.setIcon(icon("undo", t["text"] if ul else t["muted"]))
        self.b_redo.setIcon(icon("redo", t["text"] if rl else t["muted"]))

    def undo(self):
        label = self.db.undo()
        if label is None:
            self.toast("Není co vracet.")
            return
        self.refresh_all()
        self.toast(f"Zpět: {label}")

    def redo(self):
        label = self.db.redo()
        if label is None:
            self.toast("Není co opakovat.")
            return
        self.refresh_all()
        self.toast(f"Znovu: {label}")

    def refresh_all(self):
        self.year_box.blockSignals(True)
        self.year_box.clear()
        for y in self.db.years():
            self.year_box.addItem(str(y), y)
        self.year_box.setCurrentIndex(max(0, self.year_box.findData(self.year)))
        self.year_box.blockSignals(False)
        for pg in self.pages:
            pg.refresh()
        self.sync_undo()

    def on_year(self, i):
        if i < 0:
            return
        self.year = self.year_box.itemData(i)
        self.refresh_all()

    # --- první spuštění: když vedle programu leží původní HTML, naimportuje se
    def first_run(self):
        if self.db.years():
            return
        for cand in (app_dir() / "rozpocet_complete_final.html", Path.cwd() / "rozpocet_complete_final.html"):
            if cand.exists():
                try:
                    self.db.import_data(DB.read_html_budget(cand))
                    return
                except Exception:
                    pass
        self.db.ensure_year(datetime.now().year)

    # --- akce
    def add_year(self):
        years = self.db.years()
        dlg = AddYearDialog(self, max(years) + 1)
        if not dlg.exec():
            return
        y = dlg.year.value()
        if y in years:
            QMessageBox.warning(self, "Rok existuje", f"Rok {y} už existuje!")
            return
        predict, rec = dlg.predict.isChecked(), dlg.rec.isChecked()
        if predict:
            r = self.db.predict_year(y, skip_recurring=rec)
        else:
            self.db.ensure_year(y)
            r = None
        added = self.db.apply_recurring(y, list(range(1, 13)))[0] if rec else 0
        self.year = y
        self.refresh_all()
        if r:
            QMessageBox.information(
                self, "Rok vytvořen",
                f"Rok {y} vytvořen s predikcí.\n\nAnalyzováno předchozích roků: {r['years_used']}\n"
                f"Předvyplněno položek: {r['items']}\nPredikované výdaje: {fmt(r['total'])}\n\n"
                "Data jsou průměrem z předchozích let, můžeš je upravit."
                + (f"\nOpakované platby: vloženo {added} položek." if rec else ""))
        else:
            self.toast(f"Prázdný rok {y} vytvořen" + (f", vloženo {added} opakovaných plateb." if rec else "."))

    def delete_year(self):
        if len(self.db.years()) <= 1:
            QMessageBox.warning(self, "Nelze smazat", "Nelze smazat poslední rok!")
            return
        if QMessageBox.question(self, "Smazat rok", f"Opravdu smazat celý rok {self.year}? Tuto akci nejde vrátit zpět.",
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        try:
            self.db.backup(tag="pred-smazanim")
        except (OSError, sqlite3.Error) as e:
            QMessageBox.critical(self, "Záloha selhala", f"Rok se nesmazal, protože se nepodařilo vytvořit zálohu.\n\n{e}")
            return
        self.db.delete_year(self.year)
        self.year = max(self.db.years())
        self.refresh_all()
        self.toast("Rok smazán (záloha databáze je ve složce zalohy).")

    def _save(self, p, writer):
        """Uloží soubor a chybu ukáže (typicky CSV otevřené v Excelu nebo plný disk)."""
        if not p:
            return
        try:
            writer(p)
        except (OSError, ValueError, sqlite3.Error) as e:
            QMessageBox.critical(self, "Uložení selhalo", f"Soubor se nepodařilo uložit. Nemáš ho otevřený v jiném programu?\n\n{e}")
            return
        self.toast(f"Uloženo do {p}")

    def export_json(self):
        import json
        self._save(save_path(self, "Export JSON", f"rozpocet_export_{datetime.now():%Y-%m-%d}.json", "JSON (*.json)", ".json"),
                   lambda p: Path(p).write_text(json.dumps(self.db.export_data(), ensure_ascii=False, indent=2), encoding="utf-8"))

    def import_json(self):
        import json
        p, _ = QFileDialog.getOpenFileName(self, "Import JSON", "", "JSON (*.json)")
        if p:
            self._import(lambda: json.loads(Path(p).read_text(encoding="utf-8-sig")))

    def import_html(self):
        p, _ = QFileDialog.getOpenFileName(self, "Původní HTML rozpočet", "", "HTML (*.html *.htm)")
        if p:
            self._import(lambda: DB.read_html_budget(p))

    def _import(self, loader):
        if QMessageBox.question(self, "Import", "Import nahradí všechna současná data (předtím se udělá záloha). Pokračovat?",
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        try:
            data = loader()
            self.db.backup(tag="pred-importem")
            self.db.import_data(data)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "Chyba importu", f"Data se nepodařilo načíst, nic se nezměnilo.\n\n{e}")
            return
        self._after_data_change()
        self.toast("Data importována.")

    def _after_data_change(self):
        years = self.db.years()
        if not years:
            self.db.ensure_year(datetime.now().year)
            years = self.db.years()
        if self.year not in years:
            self.year = max(years)
        self.refresh_all()

    def import_xlsx(self):
        p, _ = QFileDialog.getOpenFileName(self, "Import z Excelu", "", "Excel (*.xlsx)")
        if not p:
            return

        def load():
            from import_xlsx import read_xlsx
            return read_xlsx(p)
        self._import(load)

    def export_csv(self):
        self._save(save_path(self, "Export CSV", f"rozpocet_{self.year}.csv", "CSV (*.csv)", ".csv"),
                   lambda p: self.db.export_csv(self.year, p, self.use_est))

    def export_db(self):
        self._save(save_path(self, "Uložit kopii databáze", f"rozpocet_{datetime.now():%Y-%m-%d}.db", "Databáze (*.db)", ".db"),
                   self.db.export_db)

    def backup_now(self):
        try:
            dst = self.db.backup(tag="rucne")
        except (OSError, sqlite3.Error) as e:
            QMessageBox.critical(self, "Záloha selhala", str(e))
            return
        self.toast(f"Záloha uložena: {dst}")
        self.nastaveni.refresh()

    def restore_backup(self):
        folder = self.db.backup_dir()
        p, _ = QFileDialog.getOpenFileName(self, "Obnovit ze zálohy", str(folder if folder.exists() else app_dir()),
                                           "Databáze (*.db);;Všechny soubory (*)")
        if not p:
            return
        if QMessageBox.question(self, "Obnovit ze zálohy",
                                f"Současná data se nahradí obsahem souboru:\n{p}\n\nPřed obnovou se vytvoří záloha současného stavu. Pokračovat?",
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        try:
            self.db.restore(p)
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "Obnova selhala", f"Nic se nezměnilo.\n\n{e}")
            return
        self._after_data_change()
        self.toast("Databáze obnovena ze zálohy.")

    def open_backup_dir(self):
        d = self.db.backup_dir()
        try:
            d.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            QMessageBox.critical(self, "Složka není dostupná", str(e))
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(d)))

    def change_backup_dir(self):
        d = QFileDialog.getExistingDirectory(self, "Složka se zálohami", str(self.db.backup_dir().parent))
        if d:
            self.db.set("backup_dir", d)
            self.nastaveni.refresh()
            self.toast(f"Zálohy se budou ukládat do {d}")

    def set_auto_backup(self, on):
        self.db.set("auto_backup", "1" if on else "0")


def _excepthook(etype, value, tb):
    import traceback
    txt = "".join(traceback.format_exception(etype, value, tb))
    sys.stderr.write(txt)
    try:
        with open(app_dir() / "chyby.log", "a", encoding="utf-8") as f:
            f.write(f"--- {datetime.now():%Y-%m-%d %H:%M:%S}\n{txt}\n")
    except OSError:
        pass
    win = next((w for w in QApplication.topLevelWidgets() if isinstance(w, MainWindow)), None) if QApplication.instance() else None
    if win:  # ať je vidět, že se něco nepovedlo
        win.toast(f"Něco se nepovedlo ({etype.__name__}). Podrobnosti jsou v souboru chyby.log.")


def main():
    sys.excepthook = _excepthook  # bez toho PyQt6 při jakékoli výjimce v události celý program zabije (abort)
    app = QApplication(sys.argv)
    app.setApplicationName("Rozpočet")
    QLocale.setDefault(QLocale(QLocale.Language.Czech, QLocale.Country.Czechia))
    tr = QTranslator(app)  # česká tlačítka Ano / Ne v dialozích
    if tr.load("qtbase_cs", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(tr)
    app.setDesktopFileName("rozpocet")  # Wayland: spáruje okno s rozpocet.desktop a ikonou
    app.setWindowIcon(QIcon(logo_pixmap(THEMES["mussel"], 128)))
    try:
        db = DB()
    except (OSError, sqlite3.Error) as e:
        QMessageBox.critical(None, "Rozpočet", f"Databázi se nepodařilo otevřít:\n{app_dir() / DB_NAME}\n\n{e}\n\n"
                             f"Zálohy bývají ve složce:\n{app_dir() / 'zalohy'}")
        sys.exit(1)
    backup_err = None
    try:
        db.auto_backup()
    except (OSError, sqlite3.Error) as e:  # např. nepřipojený síťový disk – program se musí spustit i tak
        backup_err = e
    win = MainWindow(db)
    win.show()
    if backup_err:
        win.toast(f"Automatická záloha se nepovedla: {backup_err}")
    code = app.exec()
    db.close()
    sys.exit(code)


if __name__ == "__main__":
    main()
