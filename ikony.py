# -*- coding: utf-8 -*-
"""Ikony a drobné grafické prvky Rozpočtu (doplní vzhled.ICONS – funguje i s originálním vzhled.py)."""
from PyQt6.QtCore import Qt, QRectF, QPointF
from PyQt6.QtGui import QPixmap, QPainter, QColor, QLinearGradient, QBrush

import vzhled
from ikony_data import EXTRA_ICONS, MONTH_STYLE

vzhled.ICONS.update(EXTRA_ICONS)

_cache = {}


def _tile(size, c1, c2, radius=0.3):
    dpr = 2.0
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    g = QLinearGradient(QPointF(0, 0), QPointF(size * dpr, size * dpr))
    g.setColorAt(0, QColor(c1))
    g.setColorAt(1, QColor(c2))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(g))
    p.drawRoundedRect(QRectF(0, 0, size * dpr, size * dpr), size * dpr * radius, size * dpr * radius)
    return pm, p, dpr


def month_pixmap(m, size=40):
    key = ("m", m, size)
    if key not in _cache:
        name, c1, c2 = MONTH_STYLE[m]
        pm, p, dpr = _tile(size, c1, c2)
        ic = vzhled.icon_pixmap(name, "#ffffff", int(size * 0.58), 1.9)
        s = size * 0.58
        p.drawPixmap(QRectF((size - s) / 2 * dpr, (size - s) / 2 * dpr, s * dpr, s * dpr), ic, QRectF(0, 0, ic.width(), ic.height()))
        p.end()
        pm.setDevicePixelRatio(dpr)
        _cache[key] = pm
    return _cache[key]


def logo_pixmap(t, size=40):
    key = ("logo", t["accent"], t["accent2"], size)
    if key not in _cache:
        pm, p, dpr = _tile(size, t["accent"], t["accent2"], 0.32)
        ic = vzhled.icon_pixmap("wallet", "#ffffff", int(size * 0.56), 1.9)
        s = size * 0.56
        p.drawPixmap(QRectF((size - s) / 2 * dpr, (size - s) / 2 * dpr, s * dpr, s * dpr), ic, QRectF(0, 0, ic.width(), ic.height()))
        p.end()
        pm.setDevicePixelRatio(dpr)
        _cache[key] = pm
    return _cache[key]


def chip_pixmap(name, color, size=36):
    """Ikona v jemně zabarveném čtverci (do karet)."""
    key = ("chip", name, color, size)
    if key not in _cache:
        dpr = 2.0
        pm = QPixmap(int(size * dpr), int(size * dpr))
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        bg = QColor(color)
        bg.setAlpha(34)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(QRectF(0, 0, size * dpr, size * dpr), size * dpr * 0.3, size * dpr * 0.3)
        s = size * 0.55
        ic = vzhled.icon_pixmap(name, color, int(s), 2.0)
        p.drawPixmap(QRectF((size - s) / 2 * dpr, (size - s) / 2 * dpr, s * dpr, s * dpr), ic, QRectF(0, 0, ic.width(), ic.height()))
        p.end()
        pm.setDevicePixelRatio(dpr)
        _cache[key] = pm
    return _cache[key]
