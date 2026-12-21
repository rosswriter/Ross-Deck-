#!/bin/bash
# Easystroke (X11 mouse, pen and touch gestures) as a .deb for the system this runs on: Debian 13, Ubuntu 24.04 or Ubuntu 26.04,
# ARM64 or AMD64. Built by .github/workflows/easystroke.yml; the packages go in ./output.
#
# Boost's serialization library (which saves your gestures) is built into the program, so a Boost upgrade on either
# system leaves Easystroke working.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
src=$here/easystroke-0.6.0
upstream=0.6.0
. /etc/os-release
case $ID in
  debian) system="debian${VERSION_ID}" ;;
  ubuntu) system="ubuntu${VERSION_ID}" ;;
  *) system=$ID ;;
esac
version="${upstream}-4${system}"
arch=$(dpkg --print-architecture)
out=$here/output
work=$(mktemp -d)
stage=$work/stage
mkdir -p "$out"
cp -r "$src" "$work/src"
cd "$work/src"
echo "$upstream" > version

libdir=$(dirname "$(gcc -print-file-name=libboost_serialization.a)")
[ -f "$libdir/libboost_serialization.a" ] || { echo "no static Boost serialization library"; exit 1; }
make -j"$(nproc)" PREFIX=/usr \
  LIBS="$libdir/libboost_serialization.a -lX11 -lXext -lXi -lXfixes -lXtst $(pkg-config gtkmm-3.0 dbus-glib-1 --libs)"
make install PREFIX=/usr DESTDIR="$stage"

# manual page, licence, changelog
help2man -N -n "X11 gesture recognition application" ./easystroke > easystroke.1
install -d "$stage/usr/share/man/man1" "$stage/usr/share/doc/easystroke"
gzip -9n < easystroke.1 > "$stage/usr/share/man/man1/easystroke.1.gz"
gzip -9n < changelog > "$stage/usr/share/doc/easystroke/changelog.gz"
cat > "$stage/usr/share/doc/easystroke/copyright" <<COPY
Easystroke 0.6.0, by Thomas Jaeger (https://github.com/thjaeger/easystroke), packaged by Jacob Ross.
Changed to build on current Debian and Ubuntu (see tools/easystroke in github.com/rosswriter/Ross-Deck-).

$(cat "$src/LICENSE")
COPY

# what it needs, read from the program itself
mkdir -p debian
printf 'Source: easystroke\n\nPackage: easystroke\nArchitecture: any\n' > debian/control
depends=$(dpkg-shlibdeps -O "$stage/usr/bin/easystroke" 2>/dev/null | sed -n 's/^shlibs:Depends=//p')
[ -n "$depends" ] || { echo "could not work out the package's dependencies"; exit 1; }

install -d "$stage/DEBIAN"
cat > "$stage/DEBIAN/control" <<CONTROL
Package: easystroke
Version: $version
Architecture: $arch
Maintainer: Jacob Ross
Installed-Size: $(du -sk --exclude=DEBIAN "$stage" | cut -f1)
Depends: $depends
Section: x11
Priority: optional
Homepage: https://github.com/thjaeger/easystroke
Description: gesture recognition for the mouse, pen and touchscreen (X11)
 Easystroke runs actions when you draw shapes on the screen: hold a mouse
 button (or the pen's), draw a stroke, and it presses keys, runs a command,
 scrolls, switches windows and more, with different gestures for different
 programs if you like.
 .
 This build works on X11 desktops only (Xfce, MATE, Cinnamon, GNOME or
 Plasma on Xorg, and RossDesk's X11 desktops); Wayland does not let a
 program watch the mouse this way.
CONTROL
dpkg-deb --root-owner-group --build "$stage" "$out/easystroke_${version}_${arch}.deb"
rm -rf "$work"
