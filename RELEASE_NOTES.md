# Rozpočet 1.0.1

Opravná verze programu na správu příjmů a výdajů (PyQt6, SQLite). Databáze z 1.0.0 funguje beze změny.

## Nejdůležitější opravy
- částky s tečkou (`12.500`) a hromadné zadání, opakované platby se nezdvojují, správná predikce roku
- ručně uložené kopie databáze se nemažou spolu se starými zálohami
- pád při překreslení měsíce, oříznutý detail měsíce, překryté částky v PDF

Celý seznam: `CHANGELOG.md`.

## Co umí
- roční přehled, měsíce, kategorie s ikonami, grafy a PDF export (měsíc i rok)
- hromadné zadávání, opakované platby, šablony měsíců, hledání, zpět/znovu
- zálohy, import (JSON, Excel) a export (JSON, CSV)
- responzivní rozložení od malého okna po velký monitor, několik motivů (výchozí Mušle)

## Stažení
| Soubor | Pro koho |
|---|---|
| `Rozpocet-1.0.1-setup.exe` | Windows – instalátor (bez administrátora, do `%LOCALAPPDATA%\Programs\Rozpocet`) |
| `Rozpocet-1.0.1-windows-x64.exe` | Windows – přenosná verze, databáze vznikne vedle souboru |
| `rozpocet_1.0.1_amd64.deb` | Debian, Ubuntu, Mint |
| `rozpocet-1.0.1-1.x86_64.rpm` | Fedora, openSUSE, RHEL |
| `rozpocet-1.0.1-1-x86_64.pkg.tar.zst` | Arch Linux, Manjaro (`sudo pacman -U soubor`) |
| `rozpocet-1.0.1-linux-x86_64.tar.gz` | ostatní Linuxy – rozbalit (např. v Ark) a spustit `install.sh` nebo přímo `rozpocet` |

Ověření stažených souborů: `SHA256SUMS.txt`.

## Kam se ukládají data
Windows instalátor: `rozpocet.db` leží ve složce programu a odinstalace ji nesmaže.
Linux balíčky: `~/.local/share/rozpocet/`.
Databáze není součástí vydání – při prvním spuštění vznikne nová.
