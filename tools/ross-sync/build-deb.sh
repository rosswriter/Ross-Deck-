#!/bin/sh
# Ross Sync as a Debian package:  build-deb.sh ARCH RCLONE-BINARY OUTPUT-DIR
# ARCH is amd64 or arm64 (the rclone binary given must be for it). Works on Debian 13 and Ubuntu 22.04 and later.
set -eu
ARCH=$1; RCLONE=$2; OUT=$3
HERE=$(cd "$(dirname "$0")" && pwd)
VERSION=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' "$HERE/ross_sync.py")
RV=$("$RCLONE" version 2>/dev/null | head -1 | sed 's/^rclone //') || RV="(bundled)"
P=$(mktemp -d)/ross-sync
mkdir -p "$P/DEBIAN" "$P/usr/bin" "$P/usr/lib/ross-sync" "$P/usr/share/applications" \
         "$P/usr/share/icons/hicolor/scalable/apps" "$P/usr/share/doc/ross-sync"
install -m 755 "$HERE/ross_sync.py" "$P/usr/lib/ross-sync/ross_sync.py"
install -m 755 "$RCLONE" "$P/usr/lib/ross-sync/rclone"
printf '#!/bin/sh\nexec python3 /usr/lib/ross-sync/ross_sync.py "$@"\n' > "$P/usr/bin/ross-sync"
chmod 755 "$P/usr/bin/ross-sync"
install -m 644 "$HERE/ross-sync.desktop" "$P/usr/share/applications/"
install -m 644 "$HERE/ross-sync.svg" "$P/usr/share/icons/hicolor/scalable/apps/"
cat > "$P/usr/share/doc/ross-sync/copyright" <<EOT
Ross Sync $VERSION, by Jacob Ross.

It includes rclone $RV (https://rclone.org), which does the syncing:
Copyright (C) 2019 by Nick Craig-Wood https://www.craig-wood.com/nick/
Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
documentation files (the "Software"), to deal in the Software without restriction, including without limitation the
rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit
persons to whom the Software is furnished to do so, subject to the following conditions: The above copyright notice
and this permission notice shall be included in all copies or substantial portions of the Software.
THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED.
EOT
SIZE=$(du -sk "$P/usr" | cut -f1)
cat > "$P/DEBIAN/control" <<EOT
Package: ross-sync
Version: $VERSION
Architecture: $ARCH
Maintainer: Jacob Ross
Installed-Size: $SIZE
Depends: python3, python3-pyqt6 | python3-pyqt5, xdg-utils
Section: net
Priority: optional
Description: simple two-way Google Drive sync
 Ross Sync keeps the Google Drive folders and files you choose (or the whole
 Drive) the same on this computer, both ways, newer over older, in one home
 folder (~/Google Drive). A file changed on both sides keeps the newer
 version and saves the older beside it. Syncing is done by the bundled
 rclone ($RV).
EOT
mkdir -p "$OUT"
dpkg-deb --root-owner-group -Zxz --build "$P" "$OUT/ross-sync_${VERSION}_${ARCH}.deb"
