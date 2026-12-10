#!/bin/sh
# Ross Pad as a Debian package (Architecture: all):  sh build-deb.sh OUT-DIR
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
OUT=$1
VER=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' "$HERE/src/rpad")
T=$(mktemp -d); D=$T/rpad
mkdir -p $D/DEBIAN $D/usr/bin $D/usr/share/applications $D/usr/share/doc/rpad
sed "s/@VERSION@/$VER/" "$HERE/debian/control" > $D/DEBIAN/control
install -m 755 "$HERE/src/rpad" $D/usr/bin/rpad
install -m 644 "$HERE/rpad.desktop" $D/usr/share/applications/rpad.desktop
for s in 16 24 32 48 64 128 256 512; do
  mkdir -p $D/usr/share/icons/hicolor/${s}x${s}/apps
  install -m 644 "$HERE/icons/ross-pad-$s.png" $D/usr/share/icons/hicolor/${s}x${s}/apps/ross-pad.png
done
mkdir -p $D/usr/share/icons/hicolor/scalable/apps
install -m 644 "$HERE/icons/ross-pad.svg" $D/usr/share/icons/hicolor/scalable/apps/ross-pad.svg
echo "Ross Pad $VER, by Jacob Ross." > $D/usr/share/doc/rpad/copyright
SIZE=$(du -sk $D/usr | cut -f1)
sed -i "/^Section:/i Installed-Size: $SIZE" $D/DEBIAN/control
mkdir -p "$OUT"
dpkg-deb --root-owner-group --build $D "$OUT/rpad_${VER}_all.deb" >/dev/null
rm -rf "$T"
echo "$OUT/rpad_${VER}_all.deb"
