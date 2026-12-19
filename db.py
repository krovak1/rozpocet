# -*- coding: utf-8 -*-
"""Databáze Rozpočtu – SQLite soubor vedle programu (rozpocet.db)."""
import json
import math
import re
import contextlib
import functools
import shutil
import sqlite3
import time
import sys
from datetime import datetime
from pathlib import Path

from kategorie import detect, info, norm, valid as valid_cat

MONTHS = ["Leden", "Únor", "Březen", "Duben", "Květen", "Červen",
          "Červenec", "Srpen", "Září", "Říjen", "Listopad", "Prosinec"]
DB_NAME = "rozpocet.db"


def move_data(src, dst):
    """Přestěhuje data verze 1.0.0 ze src do dst (jen když v dst ještě databáze není)."""
    dst.mkdir(parents=True, exist_ok=True)
    if not (src / DB_NAME).exists() or (dst / DB_NAME).exists():
        return
    con = sqlite3.connect(str(src / DB_NAME), timeout=1)
    try:
        con.execute("PRAGMA journal_mode=DELETE").fetchone()  # vše z -wal do jednoho souboru; běží-li jiná kopie, selže
    finally:
        con.close()
    shutil.move(str(src / DB_NAME), str(dst / DB_NAME))
    for name in ("zalohy", "chyby.log"):
        if (src / name).exists() and not (dst / name).exists():
            with contextlib.suppress(OSError):
                shutil.move(str(src / name), str(dst / name))


@functools.lru_cache(maxsize=1)
def app_dir():
    """Složka vedle exe (po zabalení) nebo vedle zdrojáků; když se nedá zapisovat, domovská složka."""
    frozen = getattr(sys, "frozen", False)
    base = Path(sys.executable).parent if frozen else Path(__file__).resolve().parent
    if frozen and base == Path.home() / ".local" / "bin":  # install.sh z tar.gz: data nepatří mezi programy
        alt = Path.home() / ".local" / "share" / "rozpocet"
        try:
            move_data(base, alt)
            return alt
        except (OSError, sqlite3.Error):
            return base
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


def parse_amount(s):
    """'12 500', '12.500', '1.200,50', '350,-', '99 Kč' -> číslo; když to částka není, vrátí None."""
    s = re.sub(r"(?i)kč|czk|[ \u00a0\u202f]", "", s or "").replace("−", "-")
    s = re.sub(r"(?<=\d)[,.][-–—]+$", "", s)
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"[+-]?[1-9]\d{0,2}(\.\d{3})+", s):  # tečka jako oddělovač tisíců
        s = s.replace(".", "")
    return float(s) if re.fullmatch(r"[+-]?(\d+(\.\d*)?|\.\d+)", s) else None


def _finite(v):
    """Číslo z importu; nečíselná nebo nekonečná hodnota import zastaví."""
    v = float(v)
    if not math.isfinite(v):
        raise ValueError("Soubor obsahuje neplatnou částku.")
    return v


def num(v):
    return int(v) if float(v).is_integer() else round(float(v), 2)


# ------------------------------------------------------------------ výpočty (stejná logika jako v původním HTML)
def calc_month(md, use_est=False):
    exp = round(sum(a for _, _, a in md["expenses"]), 2)
    extra = round(sum(a for _, _, a in md["extras"]), 2)
    real = md["real"]
    estimated = real is None and use_est and (md["est"] or 0) > 0
    base = real if real is not None else (md["est"] if estimated else 0)
    income = (base or 0) + extra
    return dict(exp=exp, extra=extra, base=base or 0, income=round(income, 2), saldo=round(income - exp, 2),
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
_DASH = re.compile(r"(?<=\d),[-–—]+(?=\s*(?:kč|czk|[;,\n\r]|$))", re.I)  # „350,-“
_AMT = r"[-−]?(?:\d{1,3}(?:[ \u00a0\u202f.]\d{3})+|\d+)(?:[.,]\d{1,2})?"
_TAIL = re.compile(r"^(?P<name>.*?)[\s:=]+(?P<amt>" + _AMT + r")\s*(?:kč|czk|,-|\.-)?\s*$", re.I)


def _bulk_tokens(text):
    for line in re.split(r"[\n\r]+", text or ""):
        if "\t" in line:  # řádek z Excelu se nedělí – název může obsahovat čárku
            yield line
        else:
            yield from _SPLIT.split(_DASH.sub("", line))


def parse_bulk(text):
    """'benzin 1200, jídlo 350; +prémie 5000' -> [(kind, name, amount)], [chybné řádky]"""
    rows, bad = [], []
    for raw in _bulk_tokens(text):
        tok = raw.strip()
        if not tok:
            continue
        kind = "expense"
        if tok.startswith("+"):
            kind, tok = "extra", tok[1:].strip()
        if "\t" in tok:  # vložení z Excelu: položka<TAB>částka
            parts = [p.strip() for p in tok.split("\t") if p.strip()]
            if len(parts) >= 2:
                amt = parse_amount(parts[-1])
                if amt is None:
                    bad.append(raw.strip())
                else:
                    rows.append((kind, parts[0], amt))
                continue
        m = _TAIL.match(tok)
        if not m or not m.group("name").strip():
            bad.append(raw.strip())
            continue
        rows.append((kind, m.group("name").strip(), parse_amount(m.group("amt"))))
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

    def close(self):
        self.con.close()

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
        try:
            yield
        except Exception:
            self.con.rollback()
            raise
        if all(self._snap(*s) == before[s] for s in scope):
            return  # nic se nezměnilo – nezakládat krok a nemazat „Znovu“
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
        try:
            self._restore(e["before"])
            self.con.commit()
        except Exception:
            self.con.rollback()
            src.append(e)
            raise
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
        """Vloží splatné opakované platby do měsíců. Co už v měsíci je, se nezdvojí – pozná se podle vazby na pravidlo,
        a u položek bez vazby (ručně zadané, z importu, kopie nebo šablony) podle názvu. Vrací (vloženo, přeskočeno)."""
        rules = self.recurring_list()
        ids = {r["id"] for r in rules}
        todo, skipped = [], 0
        for m in months:
            have, free = set(), {}
            for kind, name, rec in self.con.execute("SELECT kind,name,rec_id FROM items WHERE year=? AND month=?", (y, m)):
                if rec in ids:
                    have.add(rec)
                else:
                    key = (kind, norm(name).strip())
                    free[key] = free.get(key, 0) + 1
            for r in rules:
                if not self.recurring_due(r, y, m):
                    continue
                key = (r["kind"], norm(r["name"]).strip())
                if r["id"] in have:
                    skipped += 1
                elif free.get(key):
                    free[key] -= 1  # jedna položka = jedno pravidlo (dvě stejnojmenná pravidla se nepobijí)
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
    _NUM = re.compile(r"^\s*([<>]=?|=)?\s*(\d[\d \u00a0.]*(?:,\d+)?)\s*(?:kč|czk)?\s*$", re.I)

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
        if mnum and parse_amount(mnum.group(2)) is None:
            mnum = None
        q = norm(text or "").strip()
        out = []
        for iid, y, m, k, n, a, c in self.con.execute(sql, args):
            key = c or detect(k, n)
            if cat and key != cat:
                continue
            if mnum:
                v = parse_amount(mnum.group(2))
                op = mnum.group(1) or "="
                ok = {"=": a == v, ">": a > v, ">=": a >= v, "<": a < v, "<=": a <= v}[op]
                if not ok and (mnum.group(1) or q not in norm(n)):  # samotné číslo hledá i v názvu
                    continue
            elif q and q not in norm(n) and q not in norm(info(key).label):
                continue
            out.append(dict(id=iid, year=y, month=m, kind=k, name=n, amount=a, cat=key))
            if len(out) >= limit:
                break
        return out

    # --- predikce nového roku: průměr z předchozích let, ve kterých jsou nějaká data
    def predict_year(self, new_year, skip_recurring=False):
        """Pro každý měsíc průměr ročních součtů položky. skip_recurring: vynechá položky, které doplní opakované platby."""
        self.clear_undo()
        have = {r[0] for r in self.con.execute("SELECT DISTINCT year FROM items UNION SELECT year FROM months WHERE est>0 OR real IS NOT NULL")}
        years = [y for y in self.years() if y < new_year and y in have]
        rules = self.recurring_list() if skip_recurring else []
        self.ensure_year(new_year)
        n_items, total = 0, 0.0
        for m in range(1, 13):
            due = {norm(r["name"]).strip() for r in rules if r["kind"] == "expense" and self.recurring_due(r, new_year, m)}
            sums, stored, incomes = {}, {}, []
            for y in years:
                md = self.month(y, m)
                for iid, name, amt in md["expenses"]:
                    per = sums.setdefault(name, {})
                    per[y] = per.get(y, 0) + amt
                    if iid in md["stored"]:
                        stored[name] = md["stored"][iid]  # nejnovější ručně zvolená kategorie
                if md["real"]:
                    incomes.append(md["real"])
                elif md["est"]:
                    incomes.append(md["est"])
            for name, per in sums.items():
                if len(per) < len(years) * 0.3 or norm(name).strip() in due:
                    continue
                amount = round(sum(per.values()) / len(per))
                self.con.execute("INSERT INTO items(year,month,kind,name,amount,category) VALUES(?,?,?,?,?,?)",
                                 (new_year, m, "expense", name, amount, stored.get(name)))
                n_items += 1
                total += amount
            est = round(sum(incomes) / len(incomes)) if incomes else 0
            self.con.execute("UPDATE months SET est=? WHERE year=? AND month=?", (est, new_year, m))
        self.con.commit()
        return dict(years_used=len(years), items=n_items, total=total)

    # --- export / import ve formátu původního HTML (budgetData)
    def export_data(self):
        out = {}
        rules = self.recurring_list()
        order = {r["id"]: i for i, r in enumerate(rules)}  # vazba položky na pravidlo = pořadí v _opakovane
        link = {i: order[r] for i, r in self.con.execute("SELECT id,rec_id FROM items WHERE rec_id IS NOT NULL") if r in order}

        def item(key, i, n, a, stored):
            d = {key: n, "amt": num(a)}
            if i in stored:
                d["kat"] = stored[i]
            if i in link:
                d["opak"] = link[i]
            return d
        for y in self.years():
            out[str(y)] = {}
            for m in range(1, 13):
                md = self.month(y, m)
                out[str(y)][MONTHS[m - 1]] = {
                    "expenses": [item("cat", i, n, a, md["stored"]) for i, n, a in md["expenses"]],
                    "estIncome": num(md["est"]), "realIncome": None if md["real"] is None else num(md["real"]),
                    "extraIncomes": [item("desc", i, n, a, md["stored"]) for i, n, a in md["extras"]]}
        # i prázdné seznamy: import vlastního exportu pak opravdu nahradí všechno
        out["_opakovane"] = [{k: v for k, v in r.items() if k != "id"} for r in rules]
        tpl = [dict(name=t["name"], est=t["est"], items=[dict(kind=k, name=n, amount=num(a), category=c)
                                                         for k, n, a, c in self.template_items(t["id"])]) for t in self.templates()]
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
        rec_ids = []
        for r in extras.get("_opakovane") or []:
            kind, sm, em = r.get("kind", "expense"), int(r["sm"]), r.get("em")
            if kind not in ("expense", "extra") or not 1 <= sm <= 12 or (em is not None and not 1 <= int(em) <= 12):
                raise ValueError(f"Neplatná opakovaná platba „{r.get('name')}“.")
            rec_ids.append(self.con.execute(
                "INSERT INTO recurring(kind,name,amount,category,every,sy,sm,ey,em,active) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (kind, str(r["name"]), _finite(r["amount"]), valid_cat(kind, r.get("category")), max(1, int(r.get("every", 1))),
                 int(r["sy"]), sm, r.get("ey"), em, int(r.get("active", 1)))).lastrowid)

        def row(y, m, kind, name, e):
            i = e.get("opak")
            rec = rec_ids[i] if isinstance(i, int) and 0 <= i < len(rec_ids) else None
            return y, m, kind, str(name), _finite(e["amt"]), valid_cat(kind, e.get("kat")), rec
        for t in extras.get("_sablony") or []:
            tid = self.con.execute("INSERT OR REPLACE INTO templates(name,est) VALUES(?,?)", (t["name"], _finite(t.get("est") or 0))).lastrowid
            self.con.executemany("INSERT INTO template_items(template_id,kind,name,amount,category) VALUES(?,?,?,?,?)",
                                 [(tid, i["kind"], i["name"], _finite(i["amount"]), i.get("category")) for i in t.get("items", [])])
        for ys, months in data.items():
            y = int(ys)
            self.ensure_year(y, commit=False)
            for mname, md in months.items():
                if mname not in MONTHS:
                    continue
                m = MONTHS.index(mname) + 1
                self.con.execute("UPDATE months SET est=?, real=? WHERE year=? AND month=?",
                                 (_finite(md.get("estIncome") or 0), None if md.get("realIncome") is None else _finite(md["realIncome"]), y, m))
                self.con.executemany(
                    "INSERT INTO items(year,month,kind,name,amount,category,rec_id) VALUES(?,?,?,?,?,?,?)",
                    [row(y, m, "expense", e["cat"], e) for e in md.get("expenses") or []] +
                    [row(y, m, "extra", e["desc"], e) for e in md.get("extraIncomes") or []])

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
        _, per = calc_year(self.year_data(y), use_est)

        def n_(v):  # desetinná čárka – „12.5“ by český Excel převedl na datum
            return str(num(v)).replace(".", ",")
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["Měsíc", "Položka", "Výdaje", "Odhadovaný příjem", "Skutečný příjem", "Mimořádné příjmy", "Celkem příjmy", "Saldo", "Kategorie"])
            for m in range(1, 13):
                md = self.month(y, m)
                c = per[m]
                w.writerow([MONTHS[m - 1], "CELKEM", n_(c["exp"]), n_(md["est"]), "" if md["real"] is None else n_(md["real"]),
                            n_(c["extra"]), n_(c["income"]), n_(c["saldo"]), ""])
                for i, n, a in md["expenses"]:
                    w.writerow([MONTHS[m - 1], n, n_(a), "", "", "", "", "", info(md["cats"][i]).label])
                for i, n, a in md["extras"]:
                    w.writerow([MONTHS[m - 1], f"{n} (mimořádný)", "", "", "", n_(a), "", "", info(md["cats"][i]).label])

    # --- zálohy
    _BACKUP = re.compile(r"rozpocet_\d{4}-\d\d-\d\d_\d{6}(_[a-z-]+)?\.db")
    LOCAL_KEYS = ("theme", "use_est", "auto_backup", "last_auto_backup", "backup_dir", "pdf_dir")  # obnova je nemění

    def _own_backups(self, folder):
        """Jen zálohy, které vytvořil program – ručně uložené kopie (rozpocet_2026-12-19.db) se nepočítají ani nemažou."""
        return sorted(p for p in folder.glob("rozpocet_*.db") if self._BACKUP.fullmatch(p.name))

    def backup_dir(self):
        custom = self.get("backup_dir")
        return Path(custom) if custom else self.path.parent / "zalohy"

    def backup(self, folder=None, tag=""):
        """Konzistentní kopie databáze (sqlite backup API). Drží se posledních 40 záloh."""
        folder = Path(folder) if folder else self.backup_dir()
        folder.mkdir(parents=True, exist_ok=True)
        dst = folder / f"rozpocet_{datetime.now():%Y-%m-%d_%H%M%S}{'_' + tag if tag else ''}.db"
        self._copy_to(dst)
        for old in self._own_backups(folder)[:-40]:
            with contextlib.suppress(OSError):
                old.unlink()
        return dst

    def auto_backup(self):
        """Při startu max. jednou denně (lze vypnout v Nastavení)."""
        today = f"{datetime.now():%Y-%m-%d}"
        if self.get("auto_backup", "1") == "1" and self.years() and self.get("last_auto_backup") != today:
            self.backup(tag="auto")
            self.set("last_auto_backup", today)

    def backups(self):
        d = self.backup_dir()
        try:
            return self._own_backups(d)[::-1] if d.exists() else []
        except OSError:
            return []

    def _copy_to(self, dst):
        b = sqlite3.connect(str(dst))
        try:
            self.con.backup(b)
        finally:
            b.close()

    def export_db(self, dst):
        dst = Path(dst)
        if dst.exists():
            if dst.samefile(self.path):
                raise ValueError("Tohle je databáze, se kterou program právě pracuje. Zvol jiný název.")
        tmp = dst.with_name(dst.name + ".tmp")
        tmp.unlink(missing_ok=True)
        self._copy_to(tmp)
        tmp.replace(dst)

    def restore(self, path):
        """Obnoví databázi ze souboru .db; před tím udělá pojistnou zálohu současného stavu."""
        if Path(path).exists() and Path(path).samefile(self.path):
            raise ValueError("Tohle je databáze, se kterou program právě pracuje.")
        src = sqlite3.connect(str(path))
        keep = {k: self.get(k) for k in self.LOCAL_KEYS}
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
        for k, v in keep.items():
            if v is None:
                self.con.execute("DELETE FROM meta WHERE key=?", (k,))
                self.con.commit()
            else:
                self.set(k, v)
        self.clear_undo()
