# -*- coding: utf-8 -*-
"""Kategorie výdajů a příjmů: název, ikona, barva a klíčová slova pro automatické přiřazení."""
import re
import unicodedata
from collections import namedtuple

Cat = namedtuple("Cat", "key label icon color kws")

EXPENSE = [
    Cat("bydleni", "Bydlení", "home", "#5b7bd5", ("najem", "chat", "egd", "energi", "elektr", "plyn", "voda", "sedack", "nabytek", "domacnost")),
    Cat("jidlo", "Jídlo", "utensils", "#f08a4b", ("jidl", "potravin", "restaur", "svacin", "obed", "kaufland", "albert", "lidl", "billa", "tesco")),
    Cat("doprava", "Auto a doprava", "car", "#3a9ad9", ("leas", "benz", "nafta", "auto", "stk", "mhd", "parkov", "servis", "pneu", "dalnic")),
    Cat("telefon", "Telefon a internet", "phone", "#8a63d2", ("tmobile", "t-mobile", "o2", "twiato", "internet", "vodafone", "telefon")),
    Cat("pojisteni", "Pojištění", "shield", "#2fa98c", ("pojist",)),
    Cat("sporeni", "Spoření a investice", "trendup", "#17a673", ("spor", "invest", "penz", "akcie", "etf", "krypto")),
    Cat("splatky", "Půjčky a splátky", "card", "#d9534f", ("inkaso", "pujc", "pucj", "klik", "kikca", "credit", "splat", "uver", "dluh")),
    Cat("zabava", "Zábava a cestování", "play", "#e0689a", ("aqua", "netflix", "kino", "hra", "spotify", "sport", "penzion", "praha", "vylet", "dovolen", "cest", "hbo")),
    Cat("darky", "Dárky a svátky", "gift", "#d9a441", ("vanoc", "darek", "darky", "narozk", "svatb", "svatek")),
    Cat("skola", "Škola a vzdělání", "cap", "#36b0c9", ("skol", "kurz", "knih", "maturit")),
    Cat("navyky", "Nikotin a návyky", "smoke", "#7d8696", ("nikotin", "liquid", "cigar", "alkohol", "pivo")),
    Cat("technika", "Technika", "chip", "#5d6bd1", ("iphone", "grafik", "pocitac", "notebook", "mobil", "elektronik")),
    Cat("sluzby", "Úřady a služby", "briefcase", "#9a7b55", ("notar", "urad", "poplatek", "advokat", "dan")),
    Cat("ostatni", "Ostatní", "dots", "#8a94a3", ()),
]
INCOME = [
    Cat("mzda", "Mzda", "banknote", "#17a673", ("mzda", "vyplat", "plat", "brigad")),
    Cat("bonus", "Prémie a bonusy", "award", "#d9a441", ("premi", "bonus", "odmen", "13")),
    Cat("prodej", "Prodej", "tag", "#3a9ad9", ("prodej", "bazar")),
    Cat("darek", "Dárek", "gift", "#e0689a", ("darek", "dar")),
    Cat("jiny", "Jiný příjem", "plus", "#8a63d2", ()),
]
_BY_KEY = {c.key: c for c in EXPENSE + INCOME}
DEFAULT = {"expense": "ostatni", "extra": "jiny"}


def cats(kind):
    return INCOME if kind == "extra" else EXPENSE


def info(key):
    return _BY_KEY.get(key) or _BY_KEY["ostatni"]


def valid(kind, key):
    """Klíč kategorie, pokud pro daný typ existuje, jinak None (určí se podle názvu)."""
    return key if any(c.key == key for c in cats(kind)) else None


def _norm(s):
    s = unicodedata.normalize("NFKD", (s or "").lower())
    return "".join(ch for ch in s if not unicodedata.combining(ch))


norm = _norm


def detect(kind, name):
    """Odhadne kategorii podle názvu položky (O2, O3… se berou jako telefon)."""
    kws = [kw for c in cats(kind) for kw in c.kws]
    tokens = re.findall(r"[a-z0-9\-]+", _norm(name))
    for c in cats(kind):
        for kw in c.kws:
            for t in tokens:
                # přednost má delší klíčové slovo: „vodafone“ není „voda“, „sport“ není „spor(eni)“
                if t.startswith(kw) and not any(len(k) > len(kw) and k.startswith(kw) and t.startswith(k) for k in kws):
                    return c.key
    if kind == "expense" and any(re.fullmatch(r"o\d{1,2}", t) for t in tokens):
        return "telefon"
    return DEFAULT[kind]
