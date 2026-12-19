# -*- coding: utf-8 -*-
"""Testy logiky bez Qt:  python -m unittest discover -s tests -v   (spouštět ve složce rozpocet/)"""
import json
import os
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import DB, MONTHS, calc_month, calc_year, move_data, parse_amount, parse_bulk  # noqa: E402
from kategorie import detect  # noqa: E402

SAMPLE = {"2025": {"Leden": {"expenses": [{"cat": "Nájem", "amt": 12000}, {"cat": "Tmobile", "amt": 800}],
                             "estIncome": 30000, "realIncome": 32000, "extraIncomes": [{"desc": "Prémie", "amt": 5000}]},
                   "Únor": {"expenses": [{"cat": "Jídlo", "amt": 3000}], "estIncome": 30000, "realIncome": None, "extraIncomes": []}}}


def tiny_png(*_a):
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    raw = b"\x00\xff\xff\xff\xff"
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = DB(Path(self.tmp.name) / "t.db")
        self.db.import_data(SAMPLE)

    def tearDown(self):
        self.db.con.close()
        self.tmp.cleanup()


class TestDB(Base):
    def test_roundtrip_export(self):
        out = self.db.export_data()
        self.assertEqual(out["2025"]["Leden"]["expenses"][0]["cat"], "Nájem")
        self.assertIsNone(out["2025"]["Únor"]["realIncome"])

    def test_calc(self):
        c = calc_month(self.db.month(2025, 1))
        self.assertEqual((c["exp"], c["income"], c["saldo"]), (12800, 37000, 24200))
        feb = calc_month(self.db.month(2025, 2), use_est=True)
        self.assertTrue(feb["estimated"])
        self.assertEqual(feb["saldo"], 27000)
        self.assertEqual(calc_month(self.db.month(2025, 2))["saldo"], -3000)
        tot, _ = calc_year(self.db.year_data(2025), True)
        self.assertEqual(tot["exp"], 15800)

    def test_failed_import_changes_nothing(self):
        for bad in ({}, [], {"2030": {"Leden": {"expenses": [{"cat": "x", "amt": "abc"}]}}}):
            with self.assertRaises(Exception):
                self.db.import_data(bad)
        self.assertEqual(self.db.years(), [2025])

    def test_backup_restore(self):
        b = self.db.backup(tag="test")
        self.db.add_item(2025, 1, "expense", "NAVÍC", 1)
        self.db.restore(b)
        names = [n for _, n, _ in self.db.month(2025, 1)["expenses"]]
        self.assertNotIn("NAVÍC", names)
        bad = Path(self.tmp.name) / "bad.db"
        bad.write_text("nic")
        with self.assertRaises(ValueError):
            self.db.restore(bad)

    def test_predict_and_copy(self):
        r = self.db.predict_year(2026)
        self.assertEqual(r["years_used"], 1)
        self.assertGreater(r["items"], 0)
        self.assertEqual(self.db.copy_month_from(2025, 1, 2025, 3), 2)

    def test_categories_stored_and_exported(self):
        iid = self.db.month(2025, 1)["expenses"][0][0]
        self.db.set_category(iid, "zabava")
        self.assertEqual(self.db.month(2025, 1)["cats"][iid], "zabava")
        self.assertEqual(self.db.export_data()["2025"]["Leden"]["expenses"][0]["kat"], "zabava")

    def test_csv(self):
        p = Path(self.tmp.name) / "x.csv"
        self.db.export_csv(2025, p)
        self.assertIn("Kategorie", p.read_text(encoding="utf-8-sig"))


class TestUndo(Base):
    def exp(self, m=1):
        return [(n, a) for _, n, a in self.db.month(2025, m)["expenses"]]

    def test_add_delete_undo_redo(self):
        n0 = len(self.exp())
        iid = self.db.add_item(2025, 1, "expense", "Test", 5)
        self.assertEqual(len(self.exp()), n0 + 1)
        self.assertEqual(self.db.undo(), "Přidání položky")
        self.assertEqual(len(self.exp()), n0)
        self.assertEqual(self.db.redo(), "Přidání položky")
        self.assertIn(("Test", 5), self.exp())
        self.db.delete_items([iid])
        self.assertNotIn(("Test", 5), self.exp())
        self.db.undo()
        self.assertIn(("Test", 5), self.exp())  # stejné id, vrátí se i kategorie

    def test_edit_est_real_coalesce(self):
        for v in (31000, 32000, 33000):
            self.db.set_est(2025, 1, v)
        self.assertEqual(len(self.db.undo_stack), 1)
        self.db.undo()
        self.assertEqual(self.db.month(2025, 1)["est"], 30000)
        self.db.set_real(2025, 2, 100)
        self.db.undo()
        self.assertIsNone(self.db.month(2025, 2)["real"])

    def test_new_action_clears_redo_and_bulk(self):
        self.db.add_many(2025, [1, 2], [("expense", "A", 1), ("extra", "B", 2)])
        self.db.undo()
        self.assertEqual(self.db.redo_label(), "Hromadné zadání")
        self.db.add_item(2025, 1, "expense", "X", 1)
        self.assertIsNone(self.db.redo_label())
        self.assertNotIn(("A", 1), self.exp(2))

    def test_import_clears_undo(self):
        self.db.add_item(2025, 1, "expense", "X", 1)
        self.db.import_data(SAMPLE)
        self.assertIsNone(self.db.undo())


class TestRecurring(Base):
    def test_due_rules(self):
        r = dict(sy=2025, sm=3, ey=2025, em=9, every=3, active=1)
        due = [m for m in range(1, 13) if DB.recurring_due(r, 2025, m)]
        self.assertEqual(due, [3, 6, 9])
        self.assertFalse(DB.recurring_due(dict(r, active=0), 2025, 3))
        self.assertFalse(DB.recurring_due(r, 2024, 3))

    def test_apply_no_duplicates_and_undo(self):
        self.db.add_recurring("expense", "Netflix", 199, None, 1, 2025, 1)
        self.db.add_recurring("expense", "Pojištění", 4800, "pojisteni", 12, 2025, 2)
        self.assertEqual(self.db.apply_recurring(2025, [1, 2]), (3, 0))
        self.assertEqual(self.db.apply_recurring(2025, [1, 2]), (0, 3))
        self.db.undo()
        self.assertNotIn(("Netflix", 199), [(n, a) for _, n, a in self.db.month(2025, 1)["expenses"]])

    def test_export_import_keeps_rules_and_templates(self):
        self.db.add_recurring("expense", "Netflix", 199, None, 1, 2025, 1)
        self.db.save_template("Základ", 2025, 1)
        data = json.loads(json.dumps(self.db.export_data()))
        self.db.import_data(data)
        self.assertEqual([r["name"] for r in self.db.recurring_list()], ["Netflix"])
        self.assertEqual([t["name"] for t in self.db.templates()], ["Základ"])


class TestTemplatesSearch(Base):
    def test_template_apply_replace(self):
        tid, n = self.db.save_template("Leden", 2025, 1)
        self.assertEqual(n, 3)
        self.db.add_item(2025, 3, "expense", "Zbytek", 1)
        self.assertEqual(self.db.apply_template(tid, 2025, [3, 4], replace=True), 6)
        self.assertNotIn("Zbytek", [n for _, n, _ in self.db.month(2025, 3)["expenses"]])
        self.assertEqual(self.db.month(2025, 4)["est"], 30000)
        self.db.undo()
        self.assertIn("Zbytek", [n for _, n, _ in self.db.month(2025, 3)["expenses"]])
        tid2, _ = self.db.save_template("Leden", 2025, 2)  # přepíše stejnojmennou
        self.assertEqual(len(self.db.templates()), 1)
        self.assertEqual(self.db.templates()[0]["count"], 1)

    def test_search(self):
        self.assertEqual([r["name"] for r in self.db.search("najem")], ["Nájem"])
        self.assertEqual({r["name"] for r in self.db.search("telefon")}, {"Tmobile"})  # podle kategorie
        self.assertEqual([r["name"] for r in self.db.search(">5000")], ["Nájem"])
        self.assertEqual([r["name"] for r in self.db.search("=800")], ["Tmobile"])
        self.assertEqual(len(self.db.search("", kind="extra")), 1)
        self.assertEqual(len(self.db.search("", year=2024)), 0)
        self.assertEqual([r["name"] for r in self.db.search("", cat="jidlo")], ["Jídlo"])


class TestXlsx(Base):
    def test_read_workbook(self):
        try:
            import openpyxl
        except ImportError:
            self.skipTest("openpyxl není nainstalován")
        from import_xlsx import read_xlsx
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "2031"
        names1 = ["Leden", "Únor", "Březen", "Duben", "Květen", "Červen"]
        names2 = ["Červenec", "Srpen", "Září", "Říjen", "Listopad", "Prosinec"]
        for h, names in ((3, names1), (40, names2)):
            for k, n in enumerate(names):
                ws.cell(h, 1 + 2 * k, n)
                ws.cell(h, 2 + 2 * k, "Částka")
        ws["A4"], ws["B4"] = "Nájem", 12000
        ws["A5"], ws["B5"] = "sporeni", 5000
        ws["A6"], ws["B6"] = "Akcie 9000", 9000
        ws["C4"], ws["D4"] = "Pujčka", 500
        ws["A30"], ws["B30"] = "Celkem za Leden", 26000
        ws["A32"], ws["B32"], ws["D32"] = "Odhadované Příijmy", 30000, 31000
        ws["A33"], ws["B33"] = "Skutečné Příjmy", 33000
        ws["A41"], ws["B41"] = "Inkaso", 2000
        ws["A67"] = "Celkem za"
        ws["A69"], ws["K69"], ws["L69"] = "Odhadované Příijmy", "Odhadované Příijmy", 42000
        path = Path(self.tmp.name) / "t.xlsx"
        wb.save(path)
        data = read_xlsx(path)
        self.assertEqual(list(data), ["2031"])
        leden = data["2031"]["Leden"]
        self.assertEqual([(e["cat"], e["amt"]) for e in leden["expenses"]], [("Nájem", 12000), ("Spoření", 5000), ("Akcie", 9000)])
        self.assertEqual((leden["estIncome"], leden["realIncome"]), (30000, 33000))
        self.assertEqual(data["2031"]["Únor"]["expenses"][0]["cat"], "Půjčka")
        self.assertEqual(data["2031"]["Únor"]["estIncome"], 31000)
        self.assertEqual(data["2031"]["Červenec"]["expenses"][0]["cat"], "Inkaso")
        self.assertEqual(data["2031"]["Prosinec"]["estIncome"], 42000)
        self.db.import_data(data)
        self.assertIn(2031, self.db.years())


class TestParsing(unittest.TestCase):
    def test_bulk(self):
        rows, bad = parse_bulk("benzin 1200, jídlo 350; +prémie 5 000 Kč\nO2\t630\nsvačina 12,5, abc")
        self.assertEqual(rows, [("expense", "benzin", 1200.0), ("expense", "jídlo", 350.0), ("extra", "prémie", 5000.0),
                                ("expense", "O2", 630.0), ("expense", "svačina", 12.5)])
        self.assertEqual(bad, ["abc"])

    def test_detect(self):
        for name, cat in (("Nájem", "bydleni"), ("Leasing", "doprava"), ("O7", "telefon"), ("Pucjka", "splatky"),
                          ("Spoření", "sporeni"), ("Něco divného", "ostatni")):
            self.assertEqual(detect("expense", name), cat)
        self.assertEqual(detect("extra", "Prodej auta"), "prodej")


class TestPDF(Base):
    def test_pdf_modes(self):
        try:
            import reportlab  # noqa: F401
        except ImportError:
            self.skipTest("reportlab není nainstalován")
        from pdf_export import export_pdf
        for mode, pages in (("month", 1), ("year", 1), ("full", 13)):
            p = Path(self.tmp.name) / f"{mode}.pdf"
            self.assertEqual(export_pdf(self.db, 2025, mode, p, tiny_png, month=1, owner="Test"), pages)
            self.assertGreater(p.stat().st_size, 1000)


class TestOpravy101(Base):
    """Chyby opravené ve verzi 1.0.1."""

    def names(self, y, m):
        return [(n, a) for _, n, a in self.db.month(y, m)["expenses"]]

    def test_amounts(self):
        for txt, val in (("12 500", 12500), ("12.500", 12500), ("1.200,50", 1200.5), ("350,-", 350), ("99 Kč", 99), ("12,5", 12.5),
                         ("12.5", 12.5), ("-300", -300), ("0.125", 0.125), ("inf", None), ("nan", None), ("abc", None), ("", None)):
            self.assertEqual(parse_amount(txt), val, txt)

    def test_bulk(self):
        rows, bad = parse_bulk("jídlo 350,-, pivo 50,- Kč\niPhone 15 25000\nnájem 12.500\nByt 2\t500\nJídlo, pití\t1 200,50 Kč\nx\ty")
        self.assertEqual([(n, a) for _, n, a in rows], [("jídlo", 350), ("pivo", 50), ("iPhone 15", 25000), ("nájem", 12500),
                                                        ("Byt 2", 500), ("Jídlo, pití", 1200.5)])
        self.assertEqual(bad, ["x\ty"])

    def test_recurring_not_doubled(self):
        self.db.add_recurring("expense", "Netflix", 199, None, 1, 2025, 1)
        self.db.add_recurring("expense", "Pojištění", 500, None, 1, 2025, 1)
        self.db.add_recurring("expense", "Pojištění", 900, None, 1, 2025, 1)
        self.assertEqual(self.db.apply_recurring(2025, [4]), (3, 0))
        self.db.import_data(json.loads(json.dumps(self.db.export_data())))
        self.assertEqual(self.db.apply_recurring(2025, [4]), (0, 3))   # po importu JSON
        self.db.update_item(self.db.month(2025, 4)["expenses"][0][0], name="Přejmenováno")
        self.assertEqual(self.db.apply_recurring(2025, [4]), (0, 3))   # vazba přežila export i přejmenování
        self.db.add_item(2025, 5, "expense", "pojištění", 500)
        self.assertEqual(self.db.apply_recurring(2025, [5]), (2, 1))   # ručně zadaná nahradí jen jedno pravidlo

    def test_import_own_export_replaces_rules(self):
        data = self.db.export_data()
        self.db.add_recurring("expense", "Netflix", 199, None, 1, 2025, 1)
        self.db.import_data(data)
        self.assertEqual(self.db.recurring_list(), [])

    def test_import_rejects_bad_numbers(self):
        for bad in ({"estIncome": "abc"}, {"realIncome": float("inf")}, {"expenses": [{"cat": "x", "amt": float("nan")}]}):
            with self.assertRaises(ValueError):
                self.db.import_data({"2030": {"Leden": bad}})
        self.assertEqual(self.db.years(), [2025])

    def test_predict(self):
        self.db.add_item(2025, 2, "expense", "Jídlo", 2000)
        self.db.ensure_year(2026)                                      # prázdný rok průměr nekazí
        self.db.add_many(2030, [2], [("expense", "Jídlo", 99999)])     # pozdější rok není „předchozí“
        self.db.add_recurring("expense", "Nájem", 12000, None, 1, 2025, 1)
        r = self.db.predict_year(2027, skip_recurring=True)
        self.assertEqual(r["years_used"], 1)
        self.assertEqual(self.names(2027, 2), [("Jídlo", 5000)])
        self.assertEqual(self.names(2027, 1), [("Tmobile", 800)])      # Nájem doplní opakovaná platba
        self.db.apply_recurring(2027, [1])
        self.assertEqual([n for n, _ in self.names(2027, 1)].count("Nájem"), 1)

    def test_noop_keeps_redo(self):
        self.db.add_item(2025, 1, "expense", "X", 1)
        self.db.undo()
        self.db.set_real(2025, 1, 32000)
        self.assertEqual(self.db.redo_label(), "Přidání položky")

    def test_failed_write_rolls_back(self):
        with self.assertRaises(Exception):
            self.db.add_many(2025, [1], [("expense", "A", 1), ("expense", "B", None)])
        self.db.set("x", "1")                                          # commit nesmí uložit polovinu dávky
        self.assertNotIn(("A", 1), self.names(2025, 1))

    def test_backup_keeps_foreign_files_and_settings(self):
        d = Path(self.tmp.name) / "zal"
        d.mkdir()
        mine = d / "rozpocet_2020-01-01.db"
        mine.write_text("moje")
        for i in range(41):
            (d / f"rozpocet_2021-01-01_{i:06d}_auto.db").write_text("")
        old = self.db.backup()
        self.db.set("backup_dir", d)
        self.db.backup()
        self.assertTrue(mine.exists())
        self.assertEqual(len(self.db.backups()), 40)
        self.db.restore(old)
        self.assertEqual(self.db.backup_dir(), d)
        for fn in (self.db.restore, self.db.export_db):
            with self.assertRaises(ValueError):
                fn(self.db.path)

    def test_csv_decimal_comma(self):
        self.db.add_item(2025, 1, "expense", "Káva", 12.5)
        p = Path(self.tmp.name) / "x.csv"
        self.db.export_csv(2025, p)
        self.assertIn("Káva;12,5;", p.read_text(encoding="utf-8-sig"))

    def test_categories(self):
        for name, cat in (("Vodafone", "telefon"), ("Voda", "bydleni"), ("Sport", "zabava"), ("Spoření", "sporeni"), ("Penzion", "zabava"), ("Penzijko", "sporeni")):
            self.assertEqual(detect("expense", name), cat, name)

    def test_search_number_in_name(self):
        self.db.add_item(2025, 1, "expense", "iPhone 15", 25000)
        self.assertEqual([r["name"] for r in self.db.search("15")], ["iPhone 15"])
        self.assertEqual([r["name"] for r in self.db.search(">24.000")], ["iPhone 15"])

    def test_move_data(self):
        a, b = Path(self.tmp.name) / "bin", Path(self.tmp.name) / "share"
        a.mkdir()
        self.db.export_db(a / "rozpocet.db")
        move_data(a, b)
        self.assertFalse((a / "rozpocet.db").exists())
        db = DB(b / "rozpocet.db")
        self.assertEqual(db.years(), [2025])
        db.close()


class TestUI(Base):
    def test_window(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        try:
            from PyQt6.QtWidgets import QApplication
            import rozpocet
        except ImportError:
            self.skipTest("PyQt6 není nainstalováno")
        app = QApplication.instance() or QApplication([])
        for i in range(14):
            self.db.add_item(2025, 1, "expense", f"P{i}", 100, rozpocet.cat_list("expense")[i].key)
        w = rozpocet.MainWindow(self.db)
        w.show()
        for width in (1320, 900, 620):
            w.resize(width, 800)
            for i in range(7):
                w.go(i)
                app.processEvents()
            for m in (1, 2, 1):
                w.open_month(m, 2025)                                  # PyQt6 6.12: padalo v CategoryOverview
        app.processEvents()
        self.assertEqual(w.prehled.donut.sum_all, sum(a for _, a in self.db.category_group_totals(2025)))
        t = w.mesice.t_exp
        t.item(0, 1).setText("Netflix")
        self.assertEqual(t.cellWidget(0, 2).currentData(), "zabava")
        w.close()


if __name__ == "__main__":
    unittest.main()
