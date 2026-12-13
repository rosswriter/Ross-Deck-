#!/bin/bash
# VLC as an ARM64 AppImage, made from Debian 13's own VLC packages (run inside an arm64 debian:trixie container).
# Everything VLC needs comes along except the libraries every desktop already has (the AppImage project's
# exclude list: the C library, OpenGL, X11, ALSA, fontconfig…, and PulseAudio, Wayland and the video drivers), so
# it runs on an ARM64 Linux desktop with Debian 13's C library or newer (Debian 13, Ubuntu 25.04 and later).
# Network shares (smb://) work: the Samba plugin is included.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
OUT=${1:-/work/out}
apt-get update -qq
apt-get install -y -qq --no-install-recommends vlc vlc-plugin-samba vlc-plugin-access-extra vlc-l10n \
  qtwayland5 qt5-gtk-platformtheme ca-certificates curl file binutils >/dev/null
VER=$(dpkg-query -W -f='${Version}' vlc | sed 's/^[0-9]*://; s/-.*//')
ML=/usr/lib/aarch64-linux-gnu
A=/work/VLC.AppDir
rm -rf "$A"; mkdir -p "$A"/usr/{bin,lib,share,plugins} "$OUT"

cp /usr/bin/vlc "$A/usr/bin/"
cp -a $ML/vlc "$A/usr/lib/vlc"                       # plugins, vlc-cache-gen, the Lua scripts' home
cp -a /usr/share/vlc "$A/usr/share/vlc"              # Lua scripts, skins
cp -aL $ML/libvlc.so.5 $ML/libvlccore.so.9 "$A/usr/lib/"
for d in platforms xcbglintegrations imageformats platformthemes platforminputcontexts iconengines \
         wayland-decoration-client wayland-graphics-integration-client wayland-shell-integration; do
  [ -d $ML/qt5/plugins/$d ] && cp -a $ML/qt5/plugins/$d "$A/usr/plugins/"
done
mkdir -p "$A/usr/share/locale"
for mo in /usr/share/locale/*/LC_MESSAGES/vlc.mo; do d=$(dirname "$mo"); mkdir -p "$A$d"; cp "$mo" "$A$d/"; done

# the libraries they all need, over and over until nothing new turns up, leaving out the exclude list
curl -fsSL https://raw.githubusercontent.com/AppImageCommunity/pkg2appimage/master/excludelist \
  | sed 's/#.*//; s/[[:space:]]//g' | grep -v '^$' > /work/exclude
# HarfBuzz comes along after all: VLC's window needs it, and a small desktop (IceWM alone) may not have it
sed -i '/^libharfbuzz/d' /work/exclude
# and what a desktop has anyway, and must match its own drivers and sound
printf '%s\n' libpulse.so.0 libpulse-simple.so.0 libpulsecommon libwayland-client.so.0 libwayland-cursor.so.0 \
  libwayland-egl.so.1 libva.so.2 libva-drm.so.2 libva-x11.so.2 libva-wayland.so.2 libvdpau.so.1 libdbus-1.so.3 \
  libsystemd.so.0 libudev.so.1 libxkbcommon.so.0 libxkbcommon-x11.so.0 libgbm.so.1 >> /work/exclude
pass=0
while :; do
  pass=$((pass+1)); added=0
  while IFS= read -r f; do
    ldd "$f" 2>/dev/null | awk '/=> \//{print $3}' | while read -r lib; do
      n=$(basename "$lib")
      grep -qxF "$n" /work/exclude && continue
      case "$n" in libpulsecommon*) continue;; esac
      [ -e "$A/usr/lib/$n" ] && continue
      cp -L "$lib" "$A/usr/lib/$n" && echo "$n" >> /work/added
    done
  done < <(find "$A/usr" -type f \( -name '*.so*' -o -path '*/bin/*' \) -exec sh -c 'file -b "$1" | grep -q ELF && echo "$1"' _ {} \;)
  new=$(sort -u /work/added 2>/dev/null | wc -l)
  [ "$new" = "${last:-x}" ] && break
  last=$new
  [ $pass -gt 8 ] && break
done
echo "bundled $(ls "$A/usr/lib" | wc -l) libraries in $pass passes"

# the plugin list made beforehand, so VLC starts quickly
VLC_PLUGIN_PATH="$A/usr/lib/vlc/plugins" LD_LIBRARY_PATH="$A/usr/lib" "$A/usr/lib/vlc/vlc-cache-gen" "$A/usr/lib/vlc/plugins" || true

cat > "$A/AppRun" <<'RUN'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
export LD_LIBRARY_PATH="$HERE/usr/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export VLC_LIB_PATH="$HERE/usr/lib/vlc"
export VLC_PLUGIN_PATH="$HERE/usr/lib/vlc/plugins"
export VLC_DATA_PATH="$HERE/usr/share/vlc"
export QT_PLUGIN_PATH="$HERE/usr/plugins"
export TEXTDOMAINDIR="$HERE/usr/share/locale"
exec "$HERE/usr/bin/vlc" "$@"
RUN
chmod +x "$A/AppRun"
sed 's/^Exec=.*/Exec=vlc %U/; s/^TryExec=.*//; /^X-/d' /usr/share/applications/vlc.desktop > "$A/vlc.desktop"
cp /usr/share/icons/hicolor/256x256/apps/vlc.png "$A/vlc.png"
cp /usr/share/doc/vlc/copyright "$A/usr/share/vlc-copyright" 2>/dev/null || true
echo "$VER" > /work/version

cd /work
curl -fsSLo appimagetool https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-aarch64.AppImage
chmod +x appimagetool
ARCH=aarch64 APPIMAGE_EXTRACT_AND_RUN=1 ./appimagetool --no-appstream "$A" "$OUT/VLC-$VER-aarch64.AppImage"
ls -l "$OUT"
