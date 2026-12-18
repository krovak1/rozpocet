#!/bin/bash
# Z dist/Rozpocet vyrobi deb + rpm + arch/manjaro (.pkg.tar.zst) + tar.gz do slozky release/ (stejny postup jako u Dochazky).
# Pouziti: bash package_linux.sh [verze] [pre]
#   bash package_linux.sh                 -> ostra verze 1.0.0
#   bash package_linux.sh 1.0.0 rc1       -> predvydani 1.0.0~rc1
set -e
cd "$(dirname "$0")"
V="${1:-1.0.0}"; PRE="${2-}"
BIN=dist/Rozpocet
[ -f "$BIN" ] || { echo "Chybi $BIN - nejdriv spust: bash build_linux.sh"; exit 1; }
OUT=release; rm -rf pkg; mkdir -p "$OUT" pkg
DEBV="$V"; RPMREL="1"
if [ -n "$PRE" ]; then DEBV="$V~$PRE"; RPMREL="0.1.$PRE"; fi

# ikona (256x256) a .desktop soubor
if python3 -c "from PIL import Image; Image.open('icon.png').resize((256,256),Image.LANCZOS).save('pkg/icon256.png')" 2>/dev/null; then :; else cp icon.png pkg/icon256.png; fi
cat > pkg/rozpocet.desktop <<'EOF'
[Desktop Entry]
Name=Rozpocet
GenericName=Prijmy a vydaje
Comment=Sprava prijmu a vydaju
Exec=/usr/bin/rozpocet
Icon=rozpocet
Type=Application
Categories=Office;Finance;
Terminal=false
StartupWMClass=rozpocet.py
EOF
DESC="Rozpocet - sprava prijmu a vydaju (roky, mesice, kategorie, PDF export, zalohy)."

# ---------- DEB
if command -v dpkg-deb >/dev/null 2>&1; then
  P=pkg/deb; mkdir -p $P/DEBIAN $P/usr/bin $P/usr/share/applications $P/usr/share/icons/hicolor/256x256/apps
  install -m755 "$BIN" $P/usr/bin/rozpocet
  install -m644 pkg/rozpocet.desktop $P/usr/share/applications/rozpocet.desktop
  install -m644 pkg/icon256.png $P/usr/share/icons/hicolor/256x256/apps/rozpocet.png
  printf 'Package: rozpocet\nVersion: %s\nSection: utils\nPriority: optional\nArchitecture: amd64\nMaintainer: Marek Chromy <marek.chromy@hornbach.com>\nDescription: %s\n Databaze se uklada do ~/.local/share/rozpocet (po instalaci do /usr/bin nelze zapisovat vedle programu).\n' "$DEBV" "$DESC" > $P/DEBIAN/control
  dpkg-deb --build --root-owner-group $P "$OUT/rozpocet_${DEBV}_amd64.deb" >/dev/null
  echo "OK deb: $OUT/rozpocet_${DEBV}_amd64.deb"
else
  echo "!! dpkg-deb neni nainstalovan - deb se nevyrobil (Fedora: sudo dnf install dpkg)"
fi

# ---------- TAR.GZ (archiv pro Ark / bez instalace)
NAME="rozpocet-${V}${PRE:+-$PRE}"
T=pkg/tar/$NAME; mkdir -p "$T"
install -m755 "$BIN" "$T/rozpocet"
install -m644 pkg/icon256.png "$T/rozpocet.png"
cp README.md CHANGELOG.md "$T/" 2>/dev/null || true
cat > "$T/install.sh" <<'EOF'
#!/bin/bash
# Nainstaluje Rozpocet jen pro tebe (bez root): ~/.local/bin + zastupce v nabidce aplikaci.
set -e
cd "$(dirname "$0")"
install -Dm755 rozpocet "$HOME/.local/bin/rozpocet"
install -Dm644 rozpocet.png "$HOME/.local/share/icons/hicolor/256x256/apps/rozpocet.png"
mkdir -p "$HOME/.local/share/applications"
printf '[Desktop Entry]\nName=Rozpocet\nGenericName=Prijmy a vydaje\nComment=Sprava prijmu a vydaju\nExec=%s/.local/bin/rozpocet\nIcon=rozpocet\nType=Application\nCategories=Office;Finance;\nTerminal=false\nStartupWMClass=rozpocet.py\n' "$HOME" > "$HOME/.local/share/applications/rozpocet.desktop"
echo "Hotovo. Spust 'Rozpocet' z nabidky aplikaci. Databaze: ~/.local/share/rozpocet/"
EOF
chmod +x "$T/install.sh"
tar -C pkg/tar -czf "$OUT/${NAME}-linux-x86_64.tar.gz" "$NAME"
echo "OK tar.gz: $OUT/${NAME}-linux-x86_64.tar.gz"

# ---------- ARCH / MANJARO (.pkg.tar.zst)
ARCHVER="${V}${PRE}"; ARCH_OK=0
SIZE=$(( $(stat -c %s "$BIN") + $(stat -c %s pkg/icon256.png) + $(stat -c %s pkg/rozpocet.desktop) ))
if command -v makepkg >/dev/null 2>&1 && [ "$(id -u)" != 0 ]; then
  A=pkg/arch; rm -rf $A; mkdir -p $A
  cp "$BIN" $A/rozpocet; cp pkg/rozpocet.desktop pkg/icon256.png $A/
  cat > $A/PKGBUILD <<EOF
pkgname=rozpocet
pkgver=$ARCHVER
pkgrel=1
pkgdesc="Rozpocet - sprava prijmu a vydaju"
arch=('x86_64')
license=('custom')
depends=('xcb-util-cursor')
options=('!strip' '!debug')
source=('rozpocet' 'rozpocet.desktop' 'icon256.png')
sha256sums=('SKIP' 'SKIP' 'SKIP')
package() {
  install -Dm755 "\$srcdir/rozpocet" "\$pkgdir/usr/bin/rozpocet"
  install -Dm644 "\$srcdir/rozpocet.desktop" "\$pkgdir/usr/share/applications/rozpocet.desktop"
  install -Dm644 "\$srcdir/icon256.png" "\$pkgdir/usr/share/icons/hicolor/256x256/apps/rozpocet.png"
}
EOF
  if ( cd $A && PKGDEST="$PWD/../../$OUT" makepkg -f --nodeps --skipinteg --nocheck > ../makepkg.log 2>&1 ); then ARCH_OK=1; else echo "!! makepkg selhal (pkg/makepkg.log), zkousim rucni sestaveni"; tail -8 pkg/makepkg.log; fi
fi
if [ "$ARCH_OK" = 0 ]; then
  # rucne (napr. na Fedore bez makepkg): .PKGINFO + soubory v tar.zst - stejny format, jaky cte pacman -U
  if command -v zstd >/dev/null 2>&1; then
    A=pkg/archroot; rm -rf $A; mkdir -p $A/usr/bin $A/usr/share/applications $A/usr/share/icons/hicolor/256x256/apps
    install -m755 "$BIN" $A/usr/bin/rozpocet
    install -m644 pkg/rozpocet.desktop $A/usr/share/applications/rozpocet.desktop
    install -m644 pkg/icon256.png $A/usr/share/icons/hicolor/256x256/apps/rozpocet.png
    printf 'pkgname = rozpocet\npkgbase = rozpocet\npkgver = %s-1\npkgdesc = Rozpocet - sprava prijmu a vydaju\nurl = \nbuilddate = %s\npackager = Marek Chromy\nsize = %s\narch = x86_64\nlicense = custom\ndepend = xcb-util-cursor\n' "$ARCHVER" "$(date +%s)" "$SIZE" > $A/.PKGINFO
    ( cd $A && tar --owner=0 --group=0 --numeric-owner -I 'zstd -19 -T0' -cf "../../$OUT/rozpocet-$ARCHVER-1-x86_64.pkg.tar.zst" .PKGINFO usr ) && ARCH_OK=1
  else
    echo "!! zstd neni nainstalovan - arch balicek se nevyrobil (Fedora: sudo dnf install zstd)"
  fi
fi
[ "$ARCH_OK" = 1 ] && echo "OK arch/manjaro: $(ls $OUT/*.pkg.tar.zst)" || ARCH_FAIL=1

# ---------- RPM
RPM_FAIL=0
if ! command -v rpmbuild >/dev/null 2>&1 && command -v dnf >/dev/null 2>&1 && [ -t 0 ]; then
  read -rp "rpmbuild chybi. Nainstalovat ho (sudo dnf install -y rpm-build)? [a/N] " ANS
  case "$ANS" in [aAyY]*) sudo dnf install -y rpm-build || true ;; esac
fi
if command -v rpmbuild >/dev/null 2>&1; then
  DATE="$(LC_ALL=C date '+%a %b %d %Y')"
  CHLOG="%changelog
* $DATE Marek Chromy <marek.chromy@hornbach.com> - $V-$RPMREL
- Sestaveni balicku"
  HEAD="Name: rozpocet
Version: $V
Release: $RPMREL
Summary: Rozpocet - sprava prijmu a vydaju
License: Proprietary
Source0: rozpocet-root.tar.gz
BuildArch: x86_64
AutoReqProv: no
%define _build_id_links none
%define __strip /bin/true
%global debug_package %{nil}
%description
$DESC
Databaze se uklada do ~/.local/share/rozpocet."
  FILES="%files
%attr(755,root,root) /usr/bin/rozpocet
%attr(644,root,root) /usr/share/applications/rozpocet.desktop
%attr(644,root,root) /usr/share/icons/hicolor/256x256/apps/rozpocet.png"

  # strom souboru pro variantu B (stejny jako v deb)
  mkdir -p pkg/root/usr/bin pkg/root/usr/share/applications pkg/root/usr/share/icons/hicolor/256x256/apps
  install -m755 "$BIN" pkg/root/usr/bin/rozpocet
  install -m644 pkg/rozpocet.desktop pkg/root/usr/share/applications/rozpocet.desktop
  install -m644 pkg/icon256.png pkg/root/usr/share/icons/hicolor/256x256/apps/rozpocet.png
  tar -C pkg/root -czf pkg/rozpocet-root.tar.gz .

  try_rpm() {   # $1 = A (soubory se vytvori primo v %install) | B (rozbali se tarball)
    R=$PWD/pkg/rpm-$1; rm -rf "$R"; mkdir -p $R/{SPECS,SOURCES,BUILD,RPMS,BUILDROOT}
    cp "$BIN" $R/SOURCES/rozpocet; cp pkg/icon256.png $R/SOURCES/
    cp pkg/rozpocet-root.tar.gz $R/SOURCES/
    if [ "$1" = A ]; then
      cat > $R/SPECS/rozpocet.spec <<EOF
$HEAD
%install
mkdir -p %{buildroot}/usr/bin %{buildroot}/usr/share/applications %{buildroot}/usr/share/icons/hicolor/256x256/apps
install -m755 %{_sourcedir}/rozpocet %{buildroot}/usr/bin/rozpocet
install -m644 %{_sourcedir}/icon256.png %{buildroot}/usr/share/icons/hicolor/256x256/apps/rozpocet.png
printf '[Desktop Entry]\nName=Rozpocet\nGenericName=Prijmy a vydaje\nComment=Sprava prijmu a vydaju\nExec=/usr/bin/rozpocet\nIcon=rozpocet\nType=Application\nCategories=Office;Finance;\nTerminal=false\nStartupWMClass=rozpocet.py\n' > %{buildroot}/usr/share/applications/rozpocet.desktop
echo "== obsah buildroot:"; find %{buildroot} -type f
$FILES
$CHLOG
EOF
    else
      cat > $R/SPECS/rozpocet.spec <<EOF
$HEAD
%install
mkdir -p %{buildroot}
tar -xzf %{SOURCE0} -C %{buildroot}
echo "== obsah buildroot:"; find %{buildroot} -type f
$FILES
$CHLOG
EOF
    fi
    rpmbuild -bb --define "_topdir $R" $R/SPECS/rozpocet.spec > pkg/rpmbuild-$1.log 2>&1
  }

  RPM_OK=0
  for VAR in A B; do
    if try_rpm $VAR; then
      cp pkg/rpm-$VAR/RPMS/*/*.rpm "$OUT/"; RPM_OK=1
      echo "OK rpm (varianta $VAR): $(ls $OUT/*.rpm)"; break
    else
      echo "!! rpm varianta $VAR selhala (log: pkg/rpmbuild-$VAR.log), konec logu:"; tail -12 pkg/rpmbuild-$VAR.log
    fi
  done
  [ "$RPM_OK" = 1 ] || { echo "!! rpm se nevyrobil - posli mi pkg/rpmbuild-A.log a pkg/rpmbuild-B.log"; RPM_FAIL=1; }
else
  echo "!! rpmbuild neni nainstalovan - rpm se nevyrobil (Fedora: sudo dnf install rpm-build)"
  RPM_FAIL=1
fi

echo "Hotovo: $OUT/"; ls -1 "$OUT"
if [ "$RPM_FAIL" = 1 ] || [ "${ARCH_FAIL:-0}" = 1 ]; then echo; echo "!! POZOR: nektery balicek chybi (rpm/arch, viz vyse) - ostatni jsou hotove."; exit 1; fi
