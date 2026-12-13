#!/bin/bash
# Run as an ordinary user (VLC won't run as root) in a clean Debian 13 ARM64 system with a desktop's usual
# libraries: the AppImage must say its version, play a test film to the end, have its plugins, and open its window.
set -eo pipefail
cd /t
app=$(ls VLC-*-aarch64.AppImage)
export APPIMAGE_EXTRACT_AND_RUN=1 HOME=/tmp/home
mkdir -p "$HOME"
./$app --version > /tmp/ver.txt 2>&1 || { cat /tmp/ver.txt; exit 1; }
grep -q "^VLC version" /tmp/ver.txt || { cat /tmp/ver.txt; exit 1; }
head -1 /tmp/ver.txt
timeout 60 ./$app -I dummy --vout dummy --aout dummy --play-and-exit test.mp4 > /tmp/play.txt 2>&1 || { tail -20 /tmp/play.txt; exit 1; }
echo "played the test film to the end"
./$app -I dummy --list > /tmp/list.txt 2>/dev/null || true
for m in smb avcodec mp4 qt xcb_x11 gl; do
  grep -qE "^ +$m " /tmp/list.txt || { echo "MISSING plugin $m"; exit 1; }
  echo "plugin: $m"
done
xvfb-run -a -s "-screen 0 1280x800x24" bash -c "./$app --no-qt-privacy-ask --loop test.mp4 >/tmp/vlc.log 2>&1 & sleep 15; xwd -root -silent | convert xwd:- /tmp/vlc-window.png; kill -0 %1 || { echo VLC_EXITED; tail -20 /tmp/vlc.log; exit 1; }; kill %1"
colours=$(convert /tmp/vlc-window.png -format "%k" info:)
echo "window screenshot: $colours colours"
if [ "$colours" -le 50 ]; then
  echo "the screen is blank: why the window didn't open"
  QT_DEBUG_PLUGINS=1 xvfb-run -a -s "-screen 0 1280x800x24" timeout 15 ./$app -I qt -vv --no-qt-privacy-ask test.mp4 > /tmp/why.log 2>&1 || true
  grep -iE "qt|xcb|plugin|cannot|fail|error|not found|undefined" /tmp/why.log | grep -v "dbus\|mjpeg\|cannot peek" | tail -40
  exit 1
fi
cp /tmp/vlc-window.png /t/vlc-window.png
