# Rozpočet – 1.0.1 (PyQt6)

Správa příjmů a výdajů: roční přehled, měsíce, kategorie s ikonami, hromadné zadávání, opakované platby, šablony měsíců, hledání, zpět/znovu, export do PDF, zálohy.
Databáze `rozpocet.db` leží vedle programu (po zabalení vedle exe).

## Spuštění
```
pip install PyQt6 reportlab openpyxl
python3 rozpocet.py        # nebo spustit.sh / spustit.bat
```
Ve složce je hotová výchozí databáze `rozpocet.db` (data ze sešitu Vydaje-2023.xlsx, roky 2023–2028) – program ji rovnou použije.
Pro nainstalovanou verzi ji zkopíruj do `~/.local/share/rozpocet/`. Bez databáze se při prvním spuštění zkusí najít `rozpocet_complete_final.html`.
Další Excel sešity ve stejném formátu jdou nahrát v Nastavení → Import a export → Excel.

## Balení a vydání
- **Linux:** `bash build_linux.sh` sestaví `dist/Rozpocet` a vyrobí v `release/` balíčky `.deb`, `.rpm`, `.pkg.tar.zst` (Arch/Manjaro; `makepkg`, jinak ruční sestavení – potřebuje `zstd`) a archiv `-linux-x86_64.tar.gz` (rozbalit např. v Ark, `install.sh` nainstaluje program jen pro uživatele).
  Samotné balení z hotového binárku: `bash package_linux.sh [verze] [pre]`. Potřebuje `rpm-build` a `dpkg`: `sudo dnf install rpm-build dpkg`.
- **Windows:** `build_windows.bat` sestaví `dist\Rozpocet.exe`, přenosnou kopii a **instalátor NSIS** `release\Rozpocet-<verze>-setup.exe` (potřebuje [NSIS](https://nsis.sourceforge.io)).
  Instalátor se instaluje bez administrátora do `%LOCALAPPDATA%\Programs\Rozpocet`; odinstalace databázi nesmaže.
- **GitHub:** `vydat_github.bat` (Windows) nebo `vydat_github.sh` (Linux) – commit, tag `v1.0.1` a release se všemi soubory ze složky `release/` a `SHA256SUMS.txt`.
  Text vydání je v `RELEASE_NOTES.md`. Osobní data (`*.db`, zálohy, původní HTML) hlídá `.gitignore`.
- Složka `fonts/` (Noto Sans, SIL OFL) se přibalí kvůli češtině v PDF.
- Z balíčku nainstalovaný program leží v `/usr/bin`, takže databáze se ukládá do `~/.local/share/rozpocet/`.

## Moduly
`rozpocet.py` UI · `db.py` SQLite, výpočty, predikce, import/export, zálohy · `kategorie.py` kategorie a ikony ·
`pdf_export.py` PDF · `vzhled.py` + `ikony.py` + `ikony_data.py` vzhled (motivy ze Stahovače).

## Zkratky
Ctrl+1…7 přepíná stránky, Ctrl+F hledání, Ctrl+Z / Ctrl+Y zpět a znovu, Delete maže vybrané řádky v tabulce.

## Testy
`python -m unittest discover -s tests -v`

## Chyby
Neočekávané chyby se zapisují do `chyby.log` vedle databáze (program kvůli nim nespadne).
