#!/usr/bin/env bash
# Rozpocet -> GitHub: commit, tag a release (deb, rpm, tar.gz, exe/NSIS). Potrebuje git a gh (https://cli.github.com).
# Do slozky release/ dej: *.deb *.rpm *.pkg.tar.zst *-linux-x86_64.tar.gz *-setup.exe [*-windows-x64.exe]
# Pouziti: REPO=uzivatel/rozpocet bash vydat_github.sh [verze] [private|public]
set -e
cd "$(dirname "$0")"
VERSION="${1:-1.0.1}"; VIS="${2:-private}"; TAG="v$VERSION"
command -v git >/dev/null || { echo "CHYBA: chybi git"; exit 1; }
command -v gh  >/dev/null || { echo "CHYBA: chybi GitHub CLI (gh)"; exit 1; }
gh auth status >/dev/null 2>&1 || gh auth login
[ -n "$REPO" ] || read -rp "GitHub repozitar [krovak1/rozpocet]: " REPO
REPO="${REPO:-krovak1/rozpocet}"

ASSETS=(); MISSING=0
need() {  # vzor popis povinne
  local f=( $1 )
  if [ -e "${f[0]}" ]; then ASSETS+=("${f[@]}"); echo "  OK     $2"
  else echo "  CHYBI  $2"; [ "$3" = 1 ] && MISSING=1; fi
}
echo "Soubory verze $VERSION ve slozce release/ (starsi verze se nenahravaji):"
need "release/rozpocet_$VERSION*.deb" "deb" 1
need "release/rozpocet-$VERSION-*.rpm" "rpm" 1
need "release/rozpocet-$VERSION*.pkg.tar.zst" "pkg.tar.zst - Arch, Manjaro" 1
need "release/rozpocet-$VERSION*linux-x86_64.tar.gz" "tar.gz pro Ark" 1
need "release/Rozpocet-$VERSION*-setup.exe" "exe instalator (NSIS)" 1
need "release/Rozpocet-$VERSION*windows-x64.exe" "exe prenosna verze" 0
if [ "$MISSING" = 1 ]; then read -rp "Nekterym souborum chybi. Pokracovat? [a/N] " a; [[ "$a" =~ ^[aAyY]$ ]] || exit 1; fi
[ ${#ASSETS[@]} -gt 0 ] || { echo "CHYBA: release/ je prazdna"; exit 1; }
( cd release && rm -f SHA256SUMS.txt && sha256sum "${ASSETS[@]#release/}" > SHA256SUMS.txt )
ASSETS+=(release/SHA256SUMS.txt)

if [ ! -d .git ]; then   # slozka rozbalena ze zipu: navazat na to, co uz na GitHubu je
  git init -b main >/dev/null
  git remote add origin "https://github.com/$REPO.git"
  if gh repo view "$REPO" >/dev/null 2>&1 && git fetch -q origin main 2>/dev/null; then git reset -q --soft FETCH_HEAD; fi
fi
[ -n "$(git config user.email)" ] || { read -rp "E-mail pro git: " m; read -rp "Jmeno pro git: " n; git config user.email "$m"; git config user.name "$n"; }
git add -A
git diff --cached --quiet || git commit -m "Rozpocet $VERSION"
git branch -M main
gh repo view "$REPO" >/dev/null 2>&1 || gh repo create "$REPO" "--$VIS"
git remote get-url origin >/dev/null 2>&1 || git remote add origin "https://github.com/$REPO.git"
git push -u origin main
git rev-parse -q --verify "refs/tags/$TAG" >/dev/null || git tag -a "$TAG" -m "Rozpocet $VERSION"
git push origin "$TAG" || true
if gh release view "$TAG" --repo "$REPO" >/dev/null 2>&1; then
  gh release upload "$TAG" "${ASSETS[@]}" --repo "$REPO" --clobber
else
  gh release create "$TAG" "${ASSETS[@]}" --repo "$REPO" --title "Rozpocet $VERSION" --notes-file RELEASE_NOTES.md --latest
fi
echo "HOTOVO: https://github.com/$REPO/releases/tag/$TAG"
