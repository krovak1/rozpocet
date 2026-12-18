# -*- coding: utf-8 -*-
"""Import z Excelu (.xlsx) ve formátu sešitu „Výdaje“: list = rok, dva bloky (Leden–Červen, Červenec–Prosinec),
měsíc = dvojice sloupců (název položky, částka), pod výdaji řádky „Odhadované/Skutečné příjmy“.
Vrací stejnou strukturu jako původní HTML (budgetData), takže jde rovnou do DB.import_data()."""
import re

from db import MONTHS
from kategorie import norm


def _num(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"[ \u00a0]|kč|czk", "", str(v).lower()).replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


# zjevné překlepy a malá písmena z Excelu sjednotit (jinak by se jedna věc počítala jako dvě položky)
FIX = {"pujcka": "Půjčka", "pucjka": "Půjčka", "sporeni": "Spoření", "skolne": "Školné", "notar": "Notář",
       "aquapark": "Aquapark", "klik": "KLIK", "twiato": "Twiato"}


def _clean(name, amt):
    name = re.sub(r"\s+", " ", str(name)).strip()
    if norm(name) in FIX:
        return FIX[norm(name)]
    if name in ("…", "...", "."):
        return "Ostatní"
    m = re.match(r"^(.*\D)\s+(\d[\d ]*)$", name)  # „Akcie 9000“ s částkou 9000 -> „Akcie“
    if m and float(m.group(2).replace(" ", "")) == amt:
        name = m.group(1).strip()
    return name[:1].upper() + name[1:]


def read_xlsx(path):
    try:
        import openpyxl
    except ImportError as e:
        raise RuntimeError("Pro import z Excelu je potřeba balíček openpyxl:  pip install openpyxl") from e
    wb = openpyxl.load_workbook(path, data_only=True)
    out, notes = {}, []
    for ws in wb.worksheets:
        if not re.fullmatch(r"\d{4}", ws.title.strip()):
            continue
        year = ws.title.strip()
        a = lambda r: norm(str(ws.cell(r, 1).value or "")).strip()
        rows = range(1, ws.max_row + 1)
        heads = [r for r in rows if a(r) in ("leden", "cervenec")]
        if len(heads) < 2:
            notes.append(f"List {year}: nenašel jsem hlavičky Leden / Červenec, přeskakuji.")
            continue
        out[year] = {m: dict(expenses=[], estIncome=0, realIncome=None, extraIncomes=[]) for m in MONTHS}
        for blk, h in enumerate(heads[:2]):
            end = next((r for r in range(h + 1, ws.max_row + 1) if a(r).startswith("celkem")), ws.max_row + 1)
            est_row = next((r for r in range(end, min(end + 12, ws.max_row + 1)) if a(r).startswith("odhadovane pr")), None)
            real_row = next((r for r in range(end, min(end + 12, ws.max_row + 1)) if a(r).startswith("skutecne pr")), None)
            for k in range(6):
                nc, ac = 1 + 2 * k, 2 + 2 * k
                md = out[year][MONTHS[blk * 6 + k]]
                for r in range(h + 1, end):
                    name, amt = ws.cell(r, nc).value, _num(ws.cell(r, ac).value)
                    if name is None or str(name).strip() == "" or not amt:
                        continue
                    md["expenses"].append({"cat": _clean(name, amt), "amt": int(amt) if amt == int(amt) else amt})
                if est_row:
                    v = _num(ws.cell(est_row, ac).value)
                    md["estIncome"] = int(v) if v else 0
                if real_row:
                    v = _num(ws.cell(real_row, ac).value)
                    md["realIncome"] = int(v) if v else None
    if not out:
        raise ValueError("V sešitu nejsou listy pojmenované rokem (např. 2025).")
    return out
