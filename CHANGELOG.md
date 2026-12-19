# Změny

## 1.0.1 – opravy
**Data a výpočty**
- Částky `12.500`, `1.200,50` a `350,-` se čtou správně (dřív 12,5 / chyba / chyba); `inf` a `nan` se odmítnou.
- Hromadné zadání: „iPhone 15 25000“ už není 1 525 000 Kč, řádky z Excelu smí mít v názvu číslo i čárku.
- Opakované platby se nezdvojí ani po importu JSON, kopii měsíce, použití šablony nebo ručním zadání stejného názvu.
- Predikce roku: víc položek stejného jména v měsíci se sčítá (dřív se průměrovaly), berou se jen předchozí roky s daty a opakované platby se nepočítají dvakrát.
- Koláč v Přehledu: při více než 10 kategoriích sedí „Celkem“ s kartou (zbytek je v „Další“). Vratky už nekazí grafy.
- Kategorie: Vodafone není Bydlení, sport a penzion nejsou Spoření.
- CSV má desetinnou čárku (český Excel dělal z 12.5 datum).

**Zálohy a soubory**
- Mazání starých záloh se už nedotkne ručně uložených kopií databáze ve stejné složce.
- Obnova ze zálohy nemění vzhled ani složku záloh. Nedostupná složka záloh už nezabrání spuštění.
- Chyba při ukládání (např. CSV otevřené v Excelu) se ukáže, dřív skončila jen v `chyby.log`.
- Instalace z tar.gz ukládá data do `~/.local/share/rozpocet` (dřív do `~/.local/bin`); existující data se přestěhují sama.

**Ovládání a vzhled**
- Opraven pád při překreslení měsíce s PyQt6 6.12 (stránka zůstala neobnovená).
- Detail měsíce se ve výchozí velikosti okna neořezává vpravo.
- Kolečko myši nemění odhadovaný příjem. Delete maže jen v tabulce, kde se zmáčkne.
- Ručně zvolenou kategorii nepřepíše psaní názvu; po přejmenování položky se kategorie hned ukáže správně.
- Hromadné zadání předvybírá právě otevřený měsíc. Prázdná úprava nemaže „Znovu“.
- Dialogy mají česká tlačítka. Úzká lišta má ikony na střed a celý letopočet.
- PDF roku: ikony nepřekrývají částky; hlavička tabulky nezůstane sama dole na stránce.

**Vydávání**
- Deb, rpm i balíček pro Arch/Manjaro se vyrobí i bez `dpkg`, `rpm-build`, `makepkg` a `zstd` (dřív se chybějící přeskočily).
- `vydat_github` nahraje jen soubory aktuální verze a funguje i ze složky rozbalené ze zipu (naváže na historii na GitHubu).
- 34 testů (dřív 20).

## 1.0 – první stabilní verze
- Bez funkčních změn oproti RC1: seznam měsíců ukazuje jen název a celkové saldo v závorce.
- Instalátor pro Windows (NSIS, bez administrátora, databáze se při odinstalaci zachová).
- Linux: deb, rpm, balíček pro Arch Linux / Manjaro (`.pkg.tar.zst`) a archiv tar.gz s `install.sh`.
- `vydat_github.bat` / `vydat_github.sh`: commit, tag a release na GitHubu včetně kontrolních součtů; `.gitignore` chrání osobní data.

## 1.0 RC1 (release candidate)
- Seznam měsíců: za názvem měsíce je v závorce jediné číslo – celkové saldo (zeleně v plusu, červeně v minusu), stejné jako odznak v detailu měsíce.
  Pruhy příjmů a výdajů v seznamu zmizely, zůstal jen název a částka; řádky jsou nižší a vejde se jich víc.
- Označení verze 1.0 RC1; balíčky se sestavují jako `1.0.0~rc1` (deb) a `1.0.0-0.1.rc1` (rpm), ostrá verze: `bash package_linux.sh 1.0.0 ""`.
- Kontrola před vydáním: 20 automatických testů logiky, průchod všemi stránkami a akcemi (přidání/úprava/mazání, kategorie, hromadné zadání,
  opakované platby, šablony, hledání, zpět/znovu, zálohy, importy, exporty, PDF) a všemi třemi režimy responzivního rozložení.

## 1.0 beta 4 – responzivní zobrazení
- **Okno** lze zmenšit až na 620 × 520 px; při startu se velikost přizpůsobí obrazovce.
- **Boční panel** se při šířce okna pod 1100 px změní na úzkou lištu jen s ikonami (název v tooltipu, Zpět/Znovu pod sebou).
- Každá stránka si podle své šířky přepíná rozložení (≥ 980 široké, ≥ 720 střední, jinak úzké):
  - Přehled: 4 karty → 2 × 2, grafy pod sebou, tlačítka pod nadpisem.
  - Měsíce: seznam měsíců se nahradí přepínačem ‹ Leden ›, kategorie výdajů ve 3 → 2 → 1 sloupci, tlačítka jen s ikonami,
    přidávací řádek ve dvou řádcích, v nejužším režimu se skryje sloupec Kategorie v tabulkách.
  - Hromadné zadání, Tisk a PDF, Hledání, Opakované a šablony, Nastavení: bloky se řadí pod sebe, nepotřebné sloupce se schovají.
  - Stránky, které se do malého okna nevejdou, mají posuvník.
- Koláč se v úzkém prostoru překreslí: koláč nahoře, legenda pod ním; sloupcový graf používá čísla měsíců, když jsou sloupce úzké.

## 1.0 beta 3c
- Přehled: dlaždice měsíců odstraněny (stačí klik na měsíc v tabulce).
- Otevření měsíce je odolné: i kdyby se některá stránka nepodařilo obnovit, přepnutí na Měsíce proběhne vždy.

## 1.0 beta 3
- **Import z Excelu (.xlsx)** ve formátu sešitu Výdaje (Nastavení → Import a export) – `import_xlsx.py`, vyžaduje `openpyxl`.
- **Výchozí databáze `rozpocet.db`** naplněná ze sešitu Vydaje-2023.xlsx (roky 2023–2028, 72 měsíců, součty sedí s buňkami „Celkem“ v sešitu).
- **Přidat rok…**: dialog s volbou, jestli se rok předvyplní predikcí (výchozí je prázdný rok), a jestli se rovnou vloží opakované platby.
- **Přehled → měsíc**: na měsíc (ikonu, název i kterýkoli sloupec řádku) stačí jeden klik, otevře se detail. Totéž funguje i klikem na sloupce v grafu.

## 1.0 beta 2
- **Balíčky:** rpm se sestavuje ve dvou variantách (A: soubory vzniknou přímo v %install, B: rozbalení tarballu) a při chybě se zkusí druhá; do logu se vypisuje obsah buildrootu.
- **Balíčky:** `package_linux.sh` vyrobí deb i rpm (jako u Docházky), `build_linux.sh` ho volá automaticky; ikona aplikace (png/ico), .desktop soubor.
- **Zpět / Znovu** (Ctrl+Z, Ctrl+Y, tlačítka dole v bočním panelu): vrací přidání, úpravu a smazání položek, změnu kategorie a příjmů,
  hromadné zadání, kopii z minulého měsíce, vložení opakovaných plateb i použití šablony. Drobné úpravy téže věci se slučují do jednoho kroku.
  Import, obnova ze zálohy, přidání a smazání roku zpět nevrací (před nimi se dělá záloha).
- **Opakované platby**: pravidla (měsíčně, po 2 měsících, čtvrtletně, půlročně, ročně; od–do; aktivní/neaktivní). Vložení do měsíce
  nebo do celého roku – co už v měsíci je, se nezdvojí.
- **Šablony měsíců**: uložení měsíce jako šablony, použití na vybrané měsíce (přidat / nahradit, volitelně i odhad příjmu).
  Dostupné i z detailu měsíce (tlačítka „Opakované platby“ a „Šablona“).
- **Hledání** (Ctrl+F): podle názvu a kategorie bez ohledu na diakritiku i podle částky (`>1000`, `=1200`), filtry rok / typ / kategorie, dvojklik otevře měsíc.
- JSON export/import obsahuje i opakované platby a šablony (klíče `_opakovane`, `_sablony`).

## 1.0 beta 1
- Nastavení: přehledně rozdělené na Vzhled, Import/Export, Zálohy a O aplikaci.
- Import/export: JSON (formát původního HTML), CSV pro Excel, import původního HTML, uložení kopie databáze (.db).
- Zálohy: automatická denní záloha při startu (vypnutelná), ruční záloha, obnova ze zálohy, otevření a změna složky záloh,
  pojistná záloha před importem / obnovou / smazáním roku, drží se posledních 40.
- Import je transakční – při chybě v souboru se nic nezmění; neplatná záloha se odmítne.
- Hromadné zadání upozorní na nerozpoznané řádky.
- Kolečko myši nad kategorií v tabulce už nemění kategorii (posouvá stránku).
- Opraveno: pád koláčového grafu v Přehledu (0.4), neukončený painter u prázdných grafů, výjimky už nezabíjejí program (chyby.log).
- Přidány testy logiky (`python -m unittest discover -s tests -v`).

## 0.4.x
- Export do PDF (měsíc, rok na jednu stranu, celý rok), kategorie s ikonami, grafické přehledy měsíců, saldo jen ze skutečného příjmu.

## 0.1 – 0.3
- První alfa: SQLite, přehled, měsíce, hromadné zadání, motivy Mušle / Tmavý / Světlý.
