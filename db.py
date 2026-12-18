# -*- coding: utf-8 -*-
"""Databáze Rozpočtu – SQLite soubor vedle programu (rozpocet.db)."""
import json
import re
import contextlib
import functools
import sqlite3
import time
import sys
from datetime import datetime
from pathlib import Path

from kategorie import detect, info, norm, cats as cat_list

MONTHS = ["Leden", "Únor", "Březen", "Duben", "Květen", "Červen",
          "Červenec", "Srpen", "Září", "Říjen", "Listopad", "Prosinec"]
DB_NAME = "rozpocet.db"


@functools.lru_cache(maxsize=1)
def app_dir():
    """Složka vedle exe (po zabalení) nebo vedle zdrojáků; když se nedá zapisovat, domovská složka."""
    base = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
    try:
        t = base / ".zapis_test"
        t.write_text("x")
        t.unlink()
        return base
    except OSError:
        alt = Path.home() / ".local" / "share" / "rozpocet"
        alt.mkdir(parents=True, exist_ok=True)
        return alt


def fmt(v, suffix=" Kč"):
    if v is None:
        return "–"
    s = f"{round(v):,}".replace(",", "\u00a0")
    return s + suffix


def num(v):
    return int(v) if float(v).is_integer() else round(float(v), 2)


# ------------------------------------------------------------------ výpočty (stejná logika jako v původním HTML)
def calc_month(md, use_est=False):
    exp = sum(a for _, _, a in md["expenses"])
    extra = sum(a for _, _, a in md["extras"])
    real = md["real"]
    estimated = real is None and use_est and (md["est"] or 0) > 0
    base = real if real is not None else (md["est"] if estimated else 0)
    income = (base or 0) + extra
    return dict(exp=exp, extra=extra, base=base or 0, income=income, saldo=income - exp,
                estimated=estimated, real=real, est=md["est"] or 0)


def calc_year(ydata, use_est=False):
    tot = dict(exp=0, base=0, extra=0, income=0, saldo=0, est=0, estimated_months=0)
    per = {}
    for m, md in ydata.items():
        c = calc_month(md, use_est)
        per[m] = c
        for k in ("exp", "base", "extra", "income", "saldo", "est"):
            tot[k] += c[k]
        tot["estimated_months"] += 1 if c["estimated"] else 0
    return tot, per


# ------------------------------------------------------------------ hromadné zadání
_SPLIT = re.compile(r"[;\n\r]+|,(?=\s*[^\d\s])")
_TAIL = re.compile(r"^(?P<name>.*?)[\s:=]+(?P<amt>-?\d[\d \u00a0]*(?:[.,]\d+)?)\s*(?:kč|czk|,-|\.-)?\s*$", re.I)


def parse_bulk(text):
    """'benzin 1200, jídlo 350; +prémie 5000' -> [(kind, name, amount)], [chybné řádky]"""
    rows, bad = [], []
    for raw in _SPLIT.split(text or ""):
        tok = raw.strip()
        if not tok:
            continue
        kind = "expense"
        if tok.startswith("+"):
            kind, tok = "extra", tok[1:].strip()
        if "\t" in tok:  # vložení z Excelu: položka<TAB>částka
            parts = [p.strip() for p in tok.split("\t") if p.strip()]
            tok = f"{parts[0]} {parts[-1]}" if len(parts) >= 2 else tok
        m = _TAIL.match(tok)
        if not m or not m.group("name").strip():
            bad.append(raw.strip())
            continue
        amt = float(re.sub(r"[ \u00a0]", "", m.group("amt")).replace(",", "."))
        rows.append((kind, m.group("name").strip(), amt))
    return rows, bad


class DB:
    def __init__(self, path=None):
        self.path = Path(path) if path else app_dir() / DB_NAME
        self.con = sqlite3.connect(str(self.path))
        self.con.execute("PRAGMA journal_mode=WAL")
        self._init_schema()

    def _init_schema(self):
        self.con.executescript("""
            CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE IF NOT EXISTS months(
                year INTEGER NOT NULL, month INTEGER NOT NULL,
                est REAL NOT NULL DEFAULT 0, real REAL,
                PRIMARY KEY(year, month));
            CREATE TABLE IF NOT EXISTS items(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                year INTEGER NOT NULL, month INTEGER NOT NULL,
                kind TEXT NOT NULL CHECK(kind IN ('expense','extra')),
                name TEXT NOT NULL, amount REAL NOT NULL);
            CREATE INDEX IF NOT EXISTS ix_items ON items(year, month, kind);
            CREATE TABLE IF NOT EXISTS recurring(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kind TEXT NOT NULL DEFAULT 'expense', name TEXT NOT NULL, amount REAL NOT NULL, category TEXT,
                every INTEGER NOT NULL DEFAULT 1, sy INTEGER NOT NULL, sm INTEGER NOT NULL,
                ey INTEGER, em INTEGER, active INTEGER NOT NULL DEFAULT 1);
            CREATE TABLE IF NOT EXISTS templates(
                id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, est REAL);
            CREATE TABLE IF NOT EXISTS template_items(
                id INTEGER PRIMARY KEY AUTOINCREMENT, template_id INTEGER NOT NULL,
                kind TEXT NOT NULL, name TEXT NOT NULL, amount REAL NOT NULL, category TEXT);
        """)
        cols = [r[1] for r in self.con.execute("PRAGMA table_info(items)")]
        if "category" not in cols:
            self.con.execute("ALTER TABLE items ADD COLUMN category TEXT")
        if "rec_id" not in cols:
            self.con.execute("ALTER TABLE items ADD COLUMN rec_id INTEGER")
        self.con.commit()
        self.undo_stack, self.redo_stack = getattr(self, "undo_stack", []), getattr(self, "redo_stack", [])

    # --- zpět / znovu: před každou změnou se uloží stav dotčených měsíců
    def _snap(self, y, m):
        r = self.con.execute("SELECT est, real FROM months WHERE year=? AND month=?", (y, m)).fetchone()
        items = self.con.execute("SELECT id,kind,name,amount,category,rec_id FROM items WHERE year=? AND month=? ORDER BY id", (y, m)).fetchall()
        return dict(est=r[0] if r else 0, real=r[1] if r else None, items=items)

    def _restore(self, snaps):
        for (y, m), s in snaps.items():
            self.ensure_year(y, commit=False)
            self.con.execute("UPDATE months SET est=?, real=? WHERE year=? AND month=?", (s["est"], s["real"], y, m))
            self.con.execute("DELETE FROM items WHERE year=? AND month=?", (y, m))
            self.con.executemany("INSERT INTO items(id,year,month,kind,name,amount,category,rec_id) VALUES(?,?,?,?,?,?,?,?)",
                                 [(i, y, m, k, n, a, c, r) for i, k, n, a, c, r in s["items"]])

    @contextlib.contextmanager
    def _undo(self, label, scope, key=None):
        scope = sorted(set(scope))
        before = {s: self._snap(*s) for s in scope}
        yield
        now = time.monotonic()
        last = self.undo_stack[-1] if self.undo_stack else None
        if key and last and last["key"] == key and now - last["t"] < 2.0:
            last["t"] = now  # drobné úpravy téže věci se slučují do jednoho kroku
        else:
            self.undo_stack.append(dict(label=label, before=before, key=key, t=now))
            del self.undo_stack[:-100]
        self.redo_stack.clear()

    def _scope_of_items(self, ids):
        ids = list(ids)
        if not ids:
            return []
        q = ",".join("?" * len(ids))
        return [tuple(r) for r in self.con.execute(f"SELECT DISTINCT year, month FROM items WHERE id IN ({q})", ids)]

    def _swap(self, src, dst):
        if not src:
            return None
        e = src.pop()
        cur = {s: self._snap(*s) for s in e["before"]}
        self._restore(e["before"])
        self.con.commit()
        dst.append(dict(label=e["label"], before=cur, key=None, t=0))
        return e["label"]

    def undo(self):
        return self._swap(self.undo_stack, self.redo_stack)

    def redo(self):
        return self._swap(self.redo_stack, self.undo_stack)

    def undo_label(self):
        return self.undo_stack[-1]["label"] if self.undo_stack else None

    def redo_label(self):
        return self.redo_stack[-1]["label"] if self.redo_stack else None

    def clear_undo(self):
        self.undo_stack.clear()
        self.redo_stack.clear()

    # --- meta
    def get(self, key, default=None):
        r = self.con.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return r[0] if r else default

    def set(self, key, value):
        self.con.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                         (key, str(value)))
        self.con.commit()

    # --- roky
    def years(self):
        return [r[0] for r in self.con.execute("SELECT DISTINCT year FROM months ORDER BY year")]

    def ensure_year(self, y, commit=True):
        self.con.executemany("INSERT OR IGNORE INTO months(year,month) VALUES(?,?)", [(y, m) for m in range(1, 13)])
        if commit:
            self.con.commit()

    def delete_year(self, y):
        self.clear_undo()
        self.con.execute("DELETE FROM items WHERE year=?", (y,))
        self.con.execute("DELETE FROM months WHERE year=?", (y,))
        self.con.commit()

    # --- čtení
    def month(self, y, m):
        r = self.con.execute("SELECT est, real FROM months WHERE year=? AND month=?", (y, m)).fetchone()
        est, real = (r[0], r[1]) if r else (0, None)
        items = self.con.execute("SELECT id,kind,name,amount,category FROM items WHERE year=? AND month=? ORDER BY id", (y, m)).fetchall()
        return dict(est=est, real=real,
                    expenses=[(i, n, a) for i, k, n, a, _ in items if k == "expense"],
                    extras=[(i, n, a) for i, k, n, a, _ in items if k == "extra"],
                    cats={i: (c or detect(k, n)) for i, k, n, a, c in items},
                    stored={i: c for i, k, n, a, c in items if c})

    def year_data(self, y):
        return {m: self.month(y, m) for m in range(1, 13)}

    def category_totals(self, y):
        q = "SELECT name, SUM(amount) FROM items WHERE year=? AND kind='expense' GROUP BY name ORDER BY 2 DESC"
        return [(n, a) for n, a in self.con.execute(q, (y,))]

    # --- zápis (každá změna je vratitelná přes undo())
    def set_est(self, y, m, v):
        with self._undo("Změna odhadovaného příjmu", [(y, m)], key=("est", y, m)):
            self.con.execute("UPDATE months SET est=? WHERE year=? AND month=?", (v or 0, y, m))
            self.con.commit()

    def set_real(self, y, m, v):
        with self._undo("Změna skutečného příjmu", [(y, m)], key=("real", y, m)):
            self.con.execute("UPDATE months SET real=? WHERE year=? AND month=?", (v, y, m))
            self.con.commit()

    def category_group_totals(self, y, kind="expense"):
        """[(klíč kategorie, součet)] seřazeno sestupně."""
        out = {}
        for k, n, a, c in self.con.execute("SELECT kind,name,amount,category FROM items WHERE year=? AND kind=?", (y, kind)):
            key = c or detect(k, n)
            out[key] = out.get(key, 0) + a
        return sorted(out.items(), key=lambda x: -x[1])

    def set_category(self, iid, key):
        with self._undo("Změna kategorie", self._scope_of_items([iid])):
            self.con.execute("UPDATE items SET category=? WHERE id=?", (key, iid))
            self.con.commit()

    def add_item(self, y, m, kind, name, amount, cat=None):
        with self._undo("Přidání položky", [(y, m)]):
            cur = self.con.execute("INSERT INTO items(year,month,kind,name,amount,category) VALUES(?,?,?,?,?,?)", (y, m, kind, name, amount, cat))
            self.con.commit()
        return cur.lastrowid

    def add_many(self, y, months, rows):
        """rows: [(kind, name, amount)] -> přidá do každého z měsíců"""
        self.ensure_year(y)
        with self._undo("Hromadné zadání", [(y, m) for m in months]):
            self.con.executemany("INSERT INTO items(year,month,kind,name,amount) VALUES(?,?,?,?,?)",
                                 [(y, m, k, n, a) for m in months for k, n, a in rows])
            self.con.commit()
        return len(months) * len(rows)

    def update_item(self, iid, name=None, amount=None):
        with self._undo("Úprava položky", self._scope_of_items([iid]), key=("item", iid)):
            if name is not None:
                self.con.execute("UPDATE items SET name=? WHERE id=?", (name, iid))
            if amount is not None:
                self.con.execute("UPDATE items SET amount=? WHERE id=?", (amount, iid))
            self.con.commit()

    def delete_items(self, ids):
        ids = list(ids)
        with self._undo("Smazání položek" if len(ids) > 1 else "Smazání položky", self._scope_of_items(ids)):
            self.con.executemany("DELETE FROM items WHERE id=?", [(i,) for i in ids])
            self.con.commit()

    def copy_month_from(self, sy, sm, dy, dm):
        """Zkopíruje výdaje z měsíce sy/sm do dy/dm."""
        with self._undo("Kopie výdajů z minulého měsíce", [(dy, dm)]):
            cur = self.con.execute(
                "INSERT INTO items(year,month,kind,name,amount,category) "
                "SELECT ?,?,kind,name,amount,category FROM items WHERE year=? AND month=? AND kind='expense'",
                (dy, dm, sy, sm))
            self.con.commit()
        return cur.rowcount

    # --- opakované platby
    EVERY = {1: "Každý měsíc", 2: "Každé 2 měsíce", 3: "Čtvrtletně", 6: "Půlročně", 12: "Ročně"}

    def recurring_list(self):
        cols = ("id", "kind", "name", "amount", "category", "every", "sy", "sm", "ey", "em", "active")
        rows = self.con.execute("SELECT " + ",".join(cols) + " FROM recurring ORDER BY kind DESC, name").fetchall()
        return [dict(zip(cols, r)) for r in rows]

    def add_recurring(self, kind, name, amount, category, every, sy, sm, ey=None, em=None, active=1):
        cur = self.con.execute("INSERT INTO recurring(kind,name,amount,category,every,sy,sm,ey,em,active) VALUES(?,?,?,?,?,?,?,?,?,?)",
                               (kind, name, amount, category, every, sy, sm, ey, em, active))
        self.con.commit()
        return cur.lastrowid

    def update_recurring(self, rid, **f):
        allowed = {"kind", "name", "amount", "category", "every", "sy", "sm", "ey", "em", "active"}
        f = {k: v for k, v in f.items() if k in allowed}
        if f:
            self.con.execute("UPDATE recurring SET " + ",".join(f"{k}=?" for k in f) + " WHERE id=?", [*f.values(), rid])
            self.con.commit()

    def delete_recurring(self, rid):
        self.con.execute("DELETE FROM recurring WHERE id=?", (rid,))
        self.con.commit()

    @staticmethod
    def recurring_due(rule, y, m):
        idx, start = y * 12 + m, rule["sy"] * 12 + rule["sm"]
        if not rule["active"] or idx < start:
            return False
        if rule["ey"] and idx > rule["ey"] * 12 + (rule["em"] or 12):
            return False
        return (idx - start) % max(1, rule["every"]) == 0

    def apply_recurring(self, y, months):
        """Vloží splatné opakované platby do měsíců (co už tam je, se nezdvojí). Vrací (vloženo, přeskočeno)."""
        rules = self.recurring_list()
        todo, skipped = [], 0
        for m in months:
            have = {r[0] for r in self.con.execute("SELECT rec_id FROM items WHERE year=? AND month=? AND rec_id IS NOT NULL", (y, m))}
            for r in rules:
                if not self.recurring_due(r, y, m):
                    continue
                if r["id"] in have:
                    skipped += 1
                else:
                    todo.append((y, m, r["kind"], r["name"], r["amount"], r["category"], r["id"]))
        if todo:
            self.ensure_year(y)
            with self._undo("Vložení opakovaných plateb", [(y, m) for m in months]):
                self.con.executemany("INSERT INTO items(year,month,kind,name,amount,category,rec_id) VALUES(?,?,?,?,?,?,?)", todo)
                self.con.commit()
        return len(todo), skipped

    # --- šablony měsíců
    def save_template(self, name, y, m):
        md = self.month(y, m)
        items = [("expense", n, a, md["cats"][i]) for i, n, a in md["expenses"]] + \
                [("extra", n, a, md["cats"][i]) for i, n, a in md["extras"]]
        old = self.con.execute("SELECT id FROM templates WHERE name=?", (name,)).fetchone()
        if old:
            self.con.execute("DELETE FROM template_items WHERE template_id=?", (old[0],))
            self.con.execute("UPDATE templates SET est=? WHERE id=?", (md["est"], old[0]))
            tid = old[0]
        else:
            tid = self.con.execute("INSERT INTO templates(name,est) VALUES(?,?)", (name, md["est"])).lastrowid
        self.con.executemany("INSERT INTO template_items(template_id,kind,name,amount,category) VALUES(?,?,?,?,?)",
                             [(tid, *it) for it in items])
        self.con.commit()
        return tid, len(items)

    def templates(self):
        q = ("SELECT t.id, t.name, t.est, (SELECT COUNT(*) FROM template_items i WHERE i.template_id=t.id) "
             "FROM templates t ORDER BY t.name COLLATE NOCASE")
        return [dict(id=r[0], name=r[1], est=r[2] or 0, count=r[3]) for r in self.con.execute(q)]

    def template_items(self, tid):
        return self.con.execute("SELECT kind,name,amount,category FROM template_items WHERE template_id=? ORDER BY id", (tid,)).fetchall()

    def delete_template(self, tid):
        self.con.execute("DELETE FROM template_items WHERE template_id=?", (tid,))
        self.con.execute("DELETE FROM templates WHERE id=?", (tid,))
        self.con.commit()

    def apply_template(self, tid, y, months, replace=False, with_est=True):
        t = self.con.execute("SELECT est FROM templates WHERE id=?", (tid,)).fetchone()
        if not t:
            raise ValueError("Šablona neexistuje.")
        items = self.template_items(tid)
        self.ensure_year(y)
        with self._undo("Použití šablony", [(y, m) for m in months]):
            for m in months:
                if replace:
                    self.con.execute("DELETE FROM items WHERE year=? AND month=?", (y, m))
                if with_est and (t[0] or 0) > 0:
                    self.con.execute("UPDATE months SET est=? WHERE year=? AND month=? AND est=0", (t[0], y, m))
                self.con.executemany("INSERT INTO items(year,month,kind,name,amount,category) VALUES(?,?,?,?,?,?)",
                                     [(y, m, k, n, a, c) for k, n, a, c in items])
            self.con.commit()
        return len(items) * len(months)

    # --- hledání
    _NUM = re.compile(r"^\s*([<>]=?|=)?\s*(\d[\d \u00a0]*(?:[.,]\d+)?)\s*(?:kč|czk)?\s*$", re.I)

    def search(self, text="", year=None, kind=None, cat=None, limit=1000):
        """Hledá v položkách podle názvu a kategorie (bez diakritiky) nebo podle částky (např. >1000, =1200)."""
        sql, args = "SELECT id,year,month,kind,name,amount,category FROM items", []
        where = []
        if year:
            where.append("year=?")
            args.append(year)
        if kind:
            where.append("kind=?")
            args.append(kind)
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY year DESC, month DESC, id"
        mnum = self._NUM.match(text or "")
        q = norm(text or "").strip()
        out = []
        for iid, y, m, k, n, a, c in self.con.execute(sql, args):
            key = c or detect(k, n)
            if cat and key != cat:
                continue
            if mnum:
                v = float(re.sub(r"[ \u00a0]", "", mnum.group(2)).replace(",", "."))
                op = mnum.group(1) or "="
                ok = {"=": a == v, ">": a > v, ">=": a >= v, "<": a < v, "<=": a <= v}[op]
                if not ok:
                    continue
            elif q and q not in norm(n) and q not in norm(info(key).label):
                continue
            out.append(dict(id=iid, year=y, month=m, kind=k, name=n, amount=a, cat=key))
            if len(out) >= limit:
                break
        return out

    # --- predikce nového roku (stejný princip jako v původní aplikaci: průměr z předchozích let)
    def predict_year(self, new_year):
        self.clear_undo()
        years = [y for y in self.years() if y != new_year]
        self.ensure_year(new_year)
        n_items, total = 0, 0.0
        for m in range(1, 13):
            by_cat, incomes = {}, []
            for y in years:
                md = self.month(y, m)
                for _, name, amt in md["expenses"]:
                    by_cat.setdefault(name, []).append(amt)
                if md["real"]:
                    incomes.append(md["real"])
                elif md["est"]:
                    incomes.append(md["est"])
            rows = []
            for name, amts in by_cat.items():
                if years and len(amts) >= len(years) * 0.3:
                    rows.append(("expense", name, round(sum(amts) / len(amts))))
            for k, n, a in rows:
                self.con.execute("INSERT INTO items(year,month,kind,name,amount) VALUES(?,?,?,?,?)", (new_year, m, k, n, a))
                n_items += 1
                total += a
            est = round(sum(incomes) / len(incomes)) if incomes else 0
            self.con.execute("UPDATE months SET est=? WHERE year=? AND month=?", (est, new_year, m))
        self.con.commit()
        return dict(years_used=len(years), items=n_items, total=total)

    # --- export / import ve formátu původního HTML (budgetData)
    def export_data(self):
        out = {}
        for y in self.years():
            out[str(y)] = {}
            for m in range(1, 13):
                md = self.month(y, m)
                out[str(y)][MONTHS[m - 1]] = {
                    "expenses": [dict({"cat": n, "amt": num(a)}, **({"kat": md["stored"][i]} if i in md["stored"] else {}))
                                 for i, n, a in md["expenses"]],
                    "estIncome": num(md["est"]), "realIncome": None if md["real"] is None else num(md["real"]),
                    "extraIncomes": [dict({"desc": n, "amt": num(a)}, **({"kat": md["stored"][i]} if i in md["stored"] else {}))
                                     for i, n, a in md["extras"]]}
        rec = [{k: v for k, v in r.items() if k != "id"} for r in self.recurring_list()]
        if rec:
            out["_opakovane"] = rec
        tpl = [dict(name=t["name"], est=t["est"], items=[dict(kind=k, name=n, amount=num(a), category=c)
                                                         for k, n, a, c in self.template_items(t["id"])]) for t in self.templates()]
        if tpl:
            out["_sablony"] = tpl
        return out

    def import_data(self, data, replace=True):
        """Importuje data v transakci – při chybě se nic nezmění."""
        try:
            self._import_data(data, replace)
            self.con.commit()
            self.clear_undo()
        except Exception:
            self.con.rollback()
            raise

    def _import_data(self, data, replace):
        if not isinstance(data, dict) or not data:
            raise ValueError("Soubor neobsahuje data rozpočtu (očekává se objekt s roky).")
        extras = {k: v for k, v in data.items() if str(k).startswith("_")}
        data = {k: v for k, v in data.items() if not str(k).startswith("_")}
        if not data:
            raise ValueError("Soubor neobsahuje žádný rok.")
        if replace:
            self.con.execute("DELETE FROM items")
            self.con.execute("DELETE FROM months")
            if extras:
                self.con.execute("DELETE FROM recurring")
                self.con.execute("DELETE FROM template_items")
                self.con.execute("DELETE FROM templates")
        for r in extras.get("_opakovane", []):
            self.con.execute("INSERT INTO recurring(kind,name,amount,category,every,sy,sm,ey,em,active) VALUES(?,?,?,?,?,?,?,?,?,?)",
                             (r.get("kind", "expense"), r["name"], float(r["amount"]), r.get("category"), int(r.get("every", 1)),
                              int(r["sy"]), int(r["sm"]), r.get("ey"), r.get("em"), int(r.get("active", 1))))
        for t in extras.get("_sablony", []):
            tid = self.con.execute("INSERT OR REPLACE INTO templates(name,est) VALUES(?,?)", (t["name"], t.get("est") or 0)).lastrowid
            self.con.executemany("INSERT INTO template_items(template_id,kind,name,amount,category) VALUES(?,?,?,?,?)",
                                 [(tid, i["kind"], i["name"], float(i["amount"]), i.get("category")) for i in t.get("items", [])])
        for ys, months in data.items():
            y = int(ys)
            self.ensure_year(y, commit=False)
            for mname, md in months.items():
                if mname not in MONTHS:
                    continue
                m = MONTHS.index(mname) + 1
                self.con.execute("UPDATE months SET est=?, real=? WHERE year=? AND month=?",
                                 (md.get("estIncome") or 0, md.get("realIncome"), y, m))
                self.con.executemany(
                    "INSERT INTO items(year,month,kind,name,amount,category) VALUES(?,?,?,?,?,?)",
                    [(y, m, "expense", e["cat"], float(e["amt"]), e.get("kat")) for e in md.get("expenses", [])] +
                    [(y, m, "extra", e["desc"], float(e["amt"]), e.get("kat")) for e in md.get("extraIncomes", [])])

    @staticmethod
    def read_html_budget(path):
        """Vytáhne objekt budgetData z původního rozpocet_complete_final.html."""
        txt = Path(path).read_text(encoding="utf-8")
        i = txt.index("budgetData")
        start = txt.index("{", i)
        obj, _ = json.JSONDecoder().raw_decode(txt[start:])
        return obj

    def export_csv(self, y, path, use_est=False):
        import csv
        tot, per = calc_year(self.year_data(y), use_est)
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["Měsíc", "Položka", "Výdaje", "Odhadovaný příjem", "Skutečný příjem", "Mimořádné příjmy", "Celkem příjmy", "Saldo", "Kategorie"])
            for m in range(1, 13):
                md = self.month(y, m)
                c = per[m]
                w.writerow([MONTHS[m - 1], "CELKEM", num(c["exp"]), num(md["est"]), "" if md["real"] is None else num(md["real"]),
                            num(c["extra"]), num(c["income"]), num(c["saldo"])])
                for i, n, a in md["expenses"]:
                    w.writerow([MONTHS[m - 1], n, num(a), "", "", "", "", "", info(md["cats"][i]).label])
                for i, n, a in md["extras"]:
                    w.writerow([MONTHS[m - 1], f"{n} (mimořádný)", "", "", "", num(a), "", "", info(md["cats"][i]).label])

    # --- zálohy
    def backup_dir(self):
        custom = self.get("backup_dir")
        return Path(custom) if custom else self.path.parent / "zalohy"

    def backup(self, folder=None, tag=""):
        """Konzistentní kopie databáze (sqlite backup API). Drží se posledních 40 záloh."""
        folder = Path(folder) if folder else self.backup_dir()
        folder.mkdir(parents=True, exist_ok=True)
        dst = folder / f"rozpocet_{datetime.now():%Y-%m-%d_%H%M%S}{'_' + tag if tag else ''}.db"
        b = sqlite3.connect(str(dst))
        with b:
            self.con.backup(b)
        b.close()
        for old in sorted(folder.glob("rozpocet_*.db"))[:-40]:
            old.unlink(missing_ok=True)
        return dst

    def auto_backup(self):
        """Při startu max. jednou denně (lze vypnout v Nastavení)."""
        today = f"{datetime.now():%Y-%m-%d}"
        if self.get("auto_backup", "1") == "1" and self.years() and self.get("last_auto_backup") != today:
            self.backup(tag="auto")
            self.set("last_auto_backup", today)

    def backups(self):
        d = self.backup_dir()
        return sorted(d.glob("rozpocet_*.db"), reverse=True) if d.exists() else []

    def export_db(self, dst):
        b = sqlite3.connect(str(dst))
        with b:
            self.con.backup(b)
        b.close()

    def restore(self, path):
        """Obnoví databázi ze souboru .db; před tím udělá pojistnou zálohu současného stavu."""
        src = sqlite3.connect(str(path))
        try:
            try:
                tables = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            except sqlite3.DatabaseError:
                raise ValueError("Tento soubor není záloha databáze Rozpočtu.") from None
            if not {"months", "items"} <= tables:
                raise ValueError("Tento soubor není záloha databáze Rozpočtu.")
            self.con.commit()
            self.backup(tag="pred-obnovenim")
            src.backup(self.con)
        finally:
            src.close()
        self._init_schema()
        self.clear_undo()
