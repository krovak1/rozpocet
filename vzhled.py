# -*- coding: utf-8 -*-
"""Vzhled – zkrácená kopie vzhled.py ze Stahovače (stejné palety a styl).
Můžeš ji nahradit originálním vzhled.py ze Stahovače: používám jen THEMES, stylesheet, icon, NavButton, hline, ICONS."""

import os
import tempfile

from PyQt6.QtCore import Qt, QRectF, QSize
from PyQt6.QtGui import QIcon, QPixmap, QPainter, QColor
from PyQt6.QtWidgets import QPushButton, QFrame


def _theme(name, label, dark, **c):
    c.update(card=c["surface"], panel=c["surface"], input=c["surface2"], sub=c["muted"],
             err=c["danger"], dark=dark, name=name, label=label)
    return c


THEMES = {
    "dark": _theme("dark", "Tmavý", True,
                   bg="#0d1014", side="#11151a", surface="#161b21", surface2="#1c222a", hover="#232a33",
                   border="#262d36", text="#e8ebf0", muted="#8a94a3", accent="#14b8a6", accent2="#0ea5e9",
                   ok="#22c55e", warn="#f59e0b", danger="#ef4444", info="#3b82f6", sel="#123a3a", rowalt="#13181d"),
    "light": _theme("light", "Světlý", False,
                    bg="#f3f5f8", side="#ffffff", surface="#ffffff", surface2="#f0f3f6", hover="#e8edf2",
                    border="#dde3ea", text="#141a22", muted="#5f6b7a", accent="#0d9488", accent2="#0284c7",
                    ok="#16a34a", warn="#d97706", danger="#dc2626", info="#2563eb", sel="#d5f0ec", rowalt="#f7f9fb"),
    "mussel": _theme("mussel", "Mušle", False,
                     bg="#f4f2f8", side="#ece9f4", surface="#ffffff", surface2="#f4f1f9", hover="#e8e3f2",
                     border="#ddd7e8", text="#1c1e35", muted="#6a6782", accent="#3d4a8f", accent2="#7b5aa6",
                     ok="#17876a", warn="#c07812", danger="#c0334f", info="#3a6ccf", sel="#e1ddf3", rowalt="#faf8fd",
                     nacre=True),
}
THEME_ORDER = ["mussel", "dark", "light"]
PALETTE = ["#FF6384", "#36A2EB", "#FFCE56", "#4BC0C0", "#9966FF", "#FF9F40", "#FF6B6B", "#4ECDC4", "#45B7D1", "#96CEB4"]
for _t in THEMES.values():
    _t["palette"] = PALETTE
THEMES["mussel"]["palette"] = ["#3d4a8f", "#7b5aa6", "#5b8bd0", "#17876a", "#d9a441", "#c0334f",
                               "#8fa3d8", "#b48ad6", "#4fb3a5", "#e08a5b"]


def _asset(name, color):
    body = {"chev": '<path d="M6 9l6 6 6-6" fill="none" stroke="{c}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>',
            "up": '<path d="M6 15l6-6 6 6" fill="none" stroke="{c}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>',
            "check": '<path d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke="{c}" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/>'
            }[name].replace("{c}", color)
    uid = os.getuid() if hasattr(os, "getuid") else ""  # /tmp je společný pro všechny uživatele
    d = os.path.join(tempfile.gettempdir(), f"rozpocet-ui{uid}")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f"{name}_{color.strip('#')}.svg")
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            f.write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{body}</svg>')
    return path.replace("\\", "/")


def stylesheet(t):
    chev, check, up = _asset("chev", t["muted"]), _asset("check", "#ffffff"), _asset("up", t["muted"])
    extra = f"""
QComboBox::down-arrow {{ image: url("{chev}"); width: 12px; height: 12px; }}
QSpinBox {{ padding-right: 24px; }}
QSpinBox::up-button, QSpinBox::down-button {{ subcontrol-origin: border; width: 22px; border: none; background: transparent; }}
QSpinBox::up-button {{ subcontrol-position: top right; }}
QSpinBox::down-button {{ subcontrol-position: bottom right; }}
QSpinBox::up-arrow {{ image: url("{up}"); width: 10px; height: 10px; }}
QSpinBox::down-arrow {{ image: url("{chev}"); width: 10px; height: 10px; }}
QCheckBox::indicator:checked, QTableView::indicator:checked {{ image: url("{check}"); }}
"""
    if t.get("nacre"):
        extra += f"""
QFrame#Sidebar {{ background: qlineargradient(x1:0,y1:0,x2:0.4,y2:1, stop:0 #f3effa, stop:0.45 #e9eef8,
    stop:0.8 #f1eaf3, stop:1 #ebe8f5); border-right: 1px solid {t['border']}; }}
QFrame#card {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #ffffff, stop:0.6 #faf8fe, stop:1 #f1eefa);
    border: 1px solid {t['border']}; border-radius: 18px; }}
QFrame#panel {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #ffffff, stop:1 #f8f5fd);
    border: 1px solid {t['border']}; border-radius: 16px; }}
QListWidget::item:selected {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #dcd7f1, stop:1 #e8f0fb); }}
QListWidget::item:hover {{ background: #eeeaf8; }}
QHeaderView::section {{ background: #faf8fd; }}
QLabel#pagetitle {{ color: #2a2f66; }}
QWidget#Root {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #f6f3fa, stop:0.5 #f2f4f9, stop:1 #f6f1f6); }}
QPushButton#primary {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #2f3a78, stop:0.55 {t['accent']}, stop:1 {t['accent2']}); }}
"""
    return f"""
* {{ font-family: "Inter", "Noto Sans", "Cantarell", "DejaVu Sans", sans-serif; }}
QWidget {{ color: {t['text']}; font-size: 13px; }}
QMainWindow, QWidget#Root, QDialog, QMessageBox, QInputDialog {{ background: {t['bg']}; }}
QFrame#Sidebar {{ background: {t['side']}; border-right: 1px solid {t['border']}; }}
QFrame#Sidebar QLabel {{ background: transparent; }}
QLabel#brand {{ font-size: 18px; font-weight: 700; letter-spacing: .3px; background: transparent; }}
QLabel#brandsub {{ color: {t['muted']}; font-size: 11px; background: transparent; }}
QLabel#pagetitle {{ font-size: 24px; font-weight: 700; background: transparent; }}
QLabel#pagesub, QLabel#hint, QLabel#subtitle {{ color: {t['muted']}; background: transparent; }}
QLabel#hint {{ font-size: 12px; }}
QLabel#H3 {{ font-size: 14px; font-weight: 650; background: transparent; }}
QLabel#section {{ color: {t['muted']}; font-size: 11px; font-weight: 700; letter-spacing: 1px; background: transparent; }}
QLabel#bigvalue {{ font-size: 26px; font-weight: 700; background: transparent; }}
QLabel#badge {{ border-radius: 10px; padding: 4px 12px; font-weight: 700; color: white; }}
QFrame#card {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 16px; }}
QFrame#card QLabel {{ background: transparent; }}
QFrame#panel {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 12px; }}
QFrame#panel QLabel, QFrame#panel QCheckBox {{ background: transparent; }}
QFrame#hl {{ background: {t['border']}; border: none; }}

QPushButton {{ background: {t['surface2']}; border: 1px solid {t['border']}; border-radius: 9px; padding: 8px 16px; font-weight: 600; }}
QPushButton:hover {{ background: {t['hover']}; }}
QPushButton:pressed {{ background: {t['border']}; }}
QPushButton:disabled {{ color: {t['muted']}; }}
QPushButton#primary {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {t['accent']}, stop:1 {t['accent2']}); color: white; border: none; }}
QPushButton#primary:hover {{ background: {t['accent']}; }}
QPushButton#primary:disabled {{ background: {t['border']}; color: {t['muted']}; }}
QPushButton#danger {{ color: {t['danger']}; }}
QPushButton#tool {{ background: transparent; border: 1px solid transparent; border-radius: 8px; padding: 6px 10px; }}
QPushButton#tool:hover {{ background: {t['hover']}; border-color: {t['border']}; }}

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {{
    background: {t['surface2']}; border: 1px solid {t['border']}; border-radius: 8px; padding: 6px 9px;
    selection-background-color: {t['accent']}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus {{ border: 1px solid {t['accent']}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {t['surface']}; border: 1px solid {t['border']};
    selection-background-color: {t['hover']}; selection-color: {t['text']}; outline: 0; padding: 4px; }}

QTableView, QTableWidget, QListWidget {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 10px;
    gridline-color: transparent; alternate-background-color: {t['rowalt']}; selection-background-color: {t['sel']};
    selection-color: {t['text']}; outline: 0; }}
QTableView::item, QTableWidget::item {{ padding: 3px 6px; border: none; }}
QTableView::item:selected {{ background: {t['sel']}; color: {t['text']}; }}
QListWidget::item {{ padding: 6px 8px; border-radius: 12px; margin: 2px 4px; }}
QListWidget::item:selected {{ background: {t['sel']}; color: {t['text']}; }}
QListWidget::item:hover {{ background: {t['hover']}; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{ background: {t['surface']}; color: {t['muted']}; border: none; border-bottom: 1px solid {t['border']};
    border-right: 1px solid {t['border']}; padding: 7px 8px; font-weight: 600; font-size: 12px; }}
QHeaderView::section:last {{ border-right: none; }}
QTableCornerButton::section {{ background: {t['surface']}; border: none; }}
QCheckBox {{ spacing: 9px; background: transparent; }}
QCheckBox::indicator, QTableView::indicator {{ width: 16px; height: 16px; border: 2px solid {t['muted']}; border-radius: 5px; background: transparent; }}
QCheckBox::indicator:checked, QTableView::indicator:checked {{ background: {t['accent']}; border-color: {t['accent']}; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {t['border']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {t['muted']}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {t['border']}; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QToolTip {{ background: {t['surface2']}; color: {t['text']}; border: 1px solid {t['border']}; padding: 6px; border-radius: 6px; }}
QMenu {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 7px 24px 7px 12px; border-radius: 6px; }}
QMenu::item:selected {{ background: {t['hover']}; }}
QTabWidget::pane {{ border: none; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{ background: transparent; color: {t['muted']}; padding: 9px 18px; margin-right: 4px;
    border-bottom: 2px solid transparent; font-weight: 600; }}
QTabBar::tab:selected {{ color: {t['text']}; border-bottom: 2px solid {t['accent']}; }}
QTabBar::tab:hover {{ color: {t['text']}; }}
QPushButton:checked {{ background: {t['sel']}; }}
QStatusBar {{ background: transparent; color: {t['muted']}; }}
QStatusBar::item {{ border: none; }}
""" + extra


ICONS = {
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "trash": '<path d="M4 6.5h16M9.5 6.5V4h5v2.5M6 6.5l1 14h10l1-14"/>',
    "folder": '<path d="M3 6.5A1.5 1.5 0 0 1 4.5 5H9l2 2h8.5A1.5 1.5 0 0 1 21 8.5v9a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 17.5z"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7"/>',
    "download": '<path d="M12 4v11"/><path d="M7 10l5 5 5-5"/><path d="M5 20h14"/>',
    "upload": '<path d="M12 20V9"/><path d="M7 14l5-5 5 5"/><path d="M5 4h14"/>',
    "refresh": '<path d="M20 11a8 8 0 0 0-14.9-4"/><path d="M4 3v4h4"/><path d="M4 13a8 8 0 0 0 14.9 4"/><path d="M20 21v-4h-4"/>',
    "list": '<path d="M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01" stroke-width="2.2"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5M12 7.7h.01"/>',
    "palette": '<path d="M12 3a9 9 0 0 0 0 18c1.2 0 1.8-.9 1.4-2-.5-1.2.3-2.5 1.6-2.5H18a3 3 0 0 0 3-3C21 7 17 3 12 3z"/>',
    "file": '<path d="M6 2.5h8.5L19 7v14.5H6z"/><path d="M14 2.5V7h5"/>',
    "box": '<path d="M3.5 7.5 12 3.5l8.5 4v9L12 20.5l-8.5-4z"/><path d="M3.5 7.5 12 11.5l8.5-4M12 11.5v9"/>',
    "layers": '<path d="M12 3 2.5 8 12 13l9.5-5z"/><path d="M2.5 12.5 12 17.5l9.5-5M2.5 17 12 22l9.5-5"/>',
}
_cache = {}


def icon_pixmap(name, color, size=18, width=1.8):
    key = (name, color, size, width)
    if key in _cache:
        return _cache[key]
    dpr = 2.0
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.fill(Qt.GlobalColor.transparent)
    try:
        from PyQt6.QtSvg import QSvgRenderer
        body = ICONS.get(name, ICONS["info"]).replace("{c}", color)
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
               f'stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round">{body}</svg>')
        r = QSvgRenderer(svg.encode())
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r.render(p, QRectF(0, 0, size * dpr, size * dpr))
        p.end()
    except Exception:
        pass
    pm.setDevicePixelRatio(dpr)
    _cache[key] = pm
    return pm


def icon(name, color, size=18, disabled=None):
    ic = QIcon(icon_pixmap(name, color, size))
    if disabled:
        ic.addPixmap(icon_pixmap(name, disabled, size), QIcon.Mode.Disabled)
    return ic


class NavButton(QPushButton):
    """Položka boční navigace s akcentovým proužkem (jako Strážce)."""

    def __init__(self, text, icon_name, theme, checkable=True):
        super().__init__(text)
        self.icon_name = icon_name
        self.theme = theme
        self.compact = False
        self._full = text
        self.setCheckable(checkable)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(40)
        self.restyle()
        self.toggled.connect(lambda _: self.restyle())

    def set_compact(self, on):
        """Úzký panel: jen ikona (text je v tooltipu)."""
        self.compact = on
        self.setText("" if on else self._full)
        self.setToolTip(self._full if on else "")
        self.restyle()

    def restyle(self):
        t = self.theme()
        on = self.isChecked()
        pad = 0 if self.compact else 16
        bg = (f"qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 {t['sel']},stop:1 {t['hover']})" if t.get("nacre") else t["hover"])
        self.setIcon(icon(self.icon_name, t["accent"] if on else t["muted"], 20))
        self.setIconSize(QSize(20, 20))
        self.setStyleSheet(
            f"QPushButton{{text-align:{'center' if self.compact else 'left'};padding:8px {0 if self.compact else 16}px 8px {pad}px;border:none;border-radius:10px;"
            f"background:{bg if on else 'transparent'};color:{t['text'] if on else t['muted']};"
            f"font-weight:{'700' if on else '600'};font-size:13.5px;}}"
            f"QPushButton:hover{{background:{t['hover']};color:{t['text']};}}")

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.isChecked():
            t = self.theme()
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(t["accent"]))
            p.drawRoundedRect(QRectF(0, 10, 4, self.height() - 20), 2, 2)
            p.end()


def hline():
    f = QFrame()
    f.setFixedHeight(1)
    f.setObjectName("hl")
    return f
