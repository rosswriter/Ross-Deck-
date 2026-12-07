#!/bin/bash
# Builds espanso (X11) in the current system: build.sh deb | appimage. Run from the repository's root, as root, in
# a container of the system wanted. Output in tools/espanso/output.
set -euo pipefail
what=${1:-deb}
here=$(cd "$(dirname "$0")" && pwd)
src=$here/../source
out=$here/../output
mkdir -p "$out"
export DEBIAN_FRONTEND=noninteractive
apt-get update
wx=$(apt-cache search --names-only '^libwxgtk3\.[0-9]-gtk3-dev$' | sort -V | tail -1 | cut -d' ' -f1)
[ -n "$wx" ] || wx=$(apt-cache search --names-only '^libwxgtk3\.[0-9]-dev$' | sort -V | tail -1 | cut -d' ' -f1)
echo "wxWidgets: $wx"
apt-get install -y --no-install-recommends build-essential pkg-config curl ca-certificates git dpkg-dev file \
    libdbus-1-dev libx11-dev libxtst-dev libxkbcommon-dev libssl-dev "$wx"
if ! command -v cargo >/dev/null; then
    curl -sSf https://sh.rustup.rs | sh -s -- -y --profile minimal --default-toolchain stable
fi
. "$HOME/.cargo/env"
cd "$src"
cargo build --release --locked --no-default-features --features modulo,vendored-tls
bin=$src/target/release/espanso
"$bin" --version
version=$(sed -n 's/^version = "\(.*\)"/\1/p' espanso/Cargo.toml | head -1)
arch=$(dpkg --print-architecture)
. /etc/os-release

if [ "$what" = deb ]; then
    system="${ID}${VERSION_ID}"
    pkg=$(mktemp -d)/pkg
    install -D -m 0755 "$bin" "$pkg/usr/bin/espanso"
    strip "$pkg/usr/bin/espanso"
    install -D -m 0755 "$here/espanso.init" "$pkg/etc/init.d/espanso"
    install -D -m 0644 espanso/src/res/linux/espanso.desktop "$pkg/usr/share/applications/espanso.desktop"
    install -D -m 0644 espanso/src/res/linux/espanso.png "$pkg/usr/share/icons/hicolor/160x160/apps/espanso.png"
    install -D -m 0644 LICENSE "$pkg/usr/share/doc/espanso/copyright"
    # the shared libraries it uses, as the system's own packages
    tmp=$(dirname "$pkg"); mkdir -p "$tmp/debian"; echo "Source: espanso" > "$tmp/debian/control"
    deps=$(cd "$tmp" && dpkg-shlibdeps -O -e pkg/usr/bin/espanso 2>/dev/null | sed 's/^shlibs:Depends=//')
    mkdir -p "$pkg/DEBIAN"
    cat > "$pkg/DEBIAN/control" <<CONTROL
Package: espanso
Version: ${version}-1${system}
Architecture: ${arch}
Maintainer: Jacob Ross
Depends: ${deps}
Section: utils
Priority: optional
Homepage: https://espanso.org
Description: Espanso text expander (X11), with an init.d script
 Espanso ${version} (github.com/espanso/espanso, GPL-3), built for X11 desktops. Includes /etc/init.d/espanso
 (start, stop, restart, status, register, unregister) for systems without systemd, such as RossDesk.
CONTROL
    echo "/etc/init.d/espanso" > "$pkg/DEBIAN/conffiles"
    dpkg-deb --root-owner-group -b "$pkg" "$out/espanso_${version}-1${system}_${arch}.deb"
    dpkg-deb -I "$out"/*.deb | sed -n '/Package:/,/Description:/p'
else
    # AppImage: the libraries bundled with linuxdeploy, our AppRun (install-service), packed with appimagetool
    m=$(uname -m)
    tools=$(mktemp -d)
    curl -sSfL -o "$tools/linuxdeploy" "https://github.com/linuxdeploy/linuxdeploy/releases/download/continuous/linuxdeploy-$m.AppImage"
    curl -sSfL -o "$tools/appimagetool" "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-$m.AppImage"
    chmod +x "$tools"/*
    app=$(mktemp -d)/AppDir
    "$tools/linuxdeploy" --appimage-extract-and-run --appdir "$app" -e "$bin" \
        -d espanso/src/res/linux/espanso.desktop -i espanso/src/res/linux/espanso.png
    # as espanso's own AppImage: the system's libgmodule, not a bundled one (espanso issue 900)
    rm -f "$app"/usr/lib/libgmodule*
    install -D -m 0755 "$here/espanso.init" "$app/usr/share/espanso-rossdesk/espanso.init"
    rm -f "$app/AppRun"
    install -m 0755 "$here/AppRun" "$app/AppRun"
    ARCH=$m "$tools/appimagetool" --appimage-extract-and-run "$app" "$out/Espanso-${version}-x11-${arch}.AppImage"
    ls -la "$out"
fi
