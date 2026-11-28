#!/usr/bin/env bash
# Собирает .deb и плоский APT-репозиторий в dist/apt.
set -euo pipefail

VERSION="${1:?usage: build_deb.sh <version>}"
ROOT="$(mktemp -d)"
trap 'rm -rf "$ROOT"' EXIT

mkdir -p "$ROOT/DEBIAN" \
         "$ROOT/opt/gigadict" \
         "$ROOT/usr/bin" \
         "$ROOT/usr/share/applications" \
         "$ROOT/usr/share/icons/hicolor/256x256/apps" \
         "$ROOT/usr/share/doc/gigadict" \
         "$ROOT/usr/lib/udev/rules.d"

cp -a dist/GigaDict/. "$ROOT/opt/gigadict/"
chmod +x "$ROOT/opt/gigadict/GigaDict"
ln -s /opt/gigadict/GigaDict "$ROOT/usr/bin/gigadict"
cp installer/gigadict.desktop "$ROOT/usr/share/applications/gigadict.desktop"
cp assets/icon.png "$ROOT/usr/share/icons/hicolor/256x256/apps/gigadict.png"
cp installer/udev/60-gigadict.rules "$ROOT/usr/lib/udev/rules.d/60-gigadict.rules"
cp LICENSE "$ROOT/usr/share/doc/gigadict/copyright"

SIZE="$(du -sk "$ROOT/opt/gigadict" | cut -f1)"
sed -e "s/@VERSION@/$VERSION/" -e "s/@SIZE@/$SIZE/" installer/debian/control.in > "$ROOT/DEBIAN/control"
cp installer/debian/postinst installer/debian/prerm installer/debian/postrm "$ROOT/DEBIAN/"
chmod 755 "$ROOT/DEBIAN/postinst" "$ROOT/DEBIAN/prerm" "$ROOT/DEBIAN/postrm"

mkdir -p dist
DEB="dist/gigadict_${VERSION}_amd64.deb"
dpkg-deb --build --root-owner-group "$ROOT" "$DEB"

APT="dist/apt"
rm -rf "$APT"
mkdir -p "$APT"
cp "$DEB" "$APT/"
(
    cd "$APT"
    dpkg-scanpackages -m . /dev/null > Packages
    sed -i 's|^Filename: \./|Filename: |' Packages
    gzip -kf Packages
    apt-ftparchive release . > Release
)
echo "built $DEB and $APT"

