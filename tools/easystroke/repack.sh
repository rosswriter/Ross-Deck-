#!/bin/sh
# Ross's Easystroke: Ubuntu's own easystroke package, with easystroke-fix built in, so it runs on Ubuntu 26.04 and
# later (and in RossDesk) without anything else to install.  repack.sh STOCK.deb FIX.so OUTDIR
set -e
stock=$1 so=$2 out=$3
w=$(mktemp -d)
dpkg-deb -R "$stock" "$w/p"
c="$w/p/DEBIAN/control"
ver=$(sed -n 's/^Version: //p' "$c")
arch=$(sed -n 's/^Architecture: //p' "$c")
new="$ver+ross1"
mkdir -p "$w/p/usr/lib/easystroke"
mv "$w/p/usr/bin/easystroke" "$w/p/usr/lib/easystroke/easystroke.bin"
install -m 0644 "$so" "$w/p/usr/lib/easystroke/easystroke-fix.so"
cat > "$w/p/usr/bin/easystroke" <<'SH'
#!/bin/bash
# Ross's Easystroke: Easystroke with easystroke-fix built in (Ubuntu 26.04's icon loading made it stop at its
# first icon, "No child processes"). The fix is loaded into Easystroke only, and not into what its gestures start.
LD_PRELOAD="/usr/lib/easystroke/easystroke-fix.so${LD_PRELOAD:+:$LD_PRELOAD}" exec -a easystroke /usr/lib/easystroke/easystroke.bin "$@"
SH
chmod 0755 "$w/p/usr/bin/easystroke"
mkdir -p "$w/p/usr/share/doc/easystroke"
cp "$(dirname "$0")/easystroke-fix.c" "$w/p/usr/share/doc/easystroke/easystroke-fix.c"
# the version, who made it, and the old separate fix (its line in /etc/ld.so.preload) replaced
sed -i -e "s/^Version: .*/Version: $new/" -e "s/^Maintainer: .*/Maintainer: Jacob Ross/" "$c"
sed -i '/^Original-Maintainer:/d' "$c"
grep -q '^Conflicts:' "$c" && sed -i 's/^Conflicts: /Conflicts: easystroke-fix, /' "$c" || echo "Conflicts: easystroke-fix" >> "$c"
grep -q '^Replaces:' "$c" && sed -i 's/^Replaces: /Replaces: easystroke-fix, /' "$c" || echo "Replaces: easystroke-fix" >> "$c"
grep -q '^Depends:' "$c" && sed -i 's/^Depends: /Depends: bash, /' "$c"
# (the description is the last field: these lines go on the end of it)
tail -n 1 "$c" | grep -q '^ \|^Description:' || { echo "control: Description isn't last" >&2; exit 1; }
printf ' .\n Ross'"'"'s build: with easystroke-fix built in, so it runs on Ubuntu 26.04 and\n later (GTK loads icons with helper processes, which Easystroke would\n otherwise throw away before GTK could use them).\n' >> "$c"
pi="$w/p/DEBIAN/postinst"
[ -f "$pi" ] || printf '#!/bin/sh\nset -e\n' > "$pi"
cat >> "$pi" <<'SH'
# the separate easystroke-fix used /etc/ld.so.preload: not needed any more
if [ "$1" = configure ] && [ -f /etc/ld.so.preload ]; then
  grep -vxF /usr/lib/easystroke-fix/easystroke-fix.so /etc/ld.so.preload > /etc/ld.so.preload.new || true
  if [ -s /etc/ld.so.preload.new ]; then mv /etc/ld.so.preload.new /etc/ld.so.preload; else rm -f /etc/ld.so.preload.new /etc/ld.so.preload; fi
fi
SH
chmod 0755 "$w/p/DEBIAN/postinst"
# md5sums: the files moved and added
( cd "$w/p" && find usr -type f -print0 | sort -z | xargs -0 md5sum > DEBIAN/md5sums )
mkdir -p "$out"
dpkg-deb --root-owner-group -b "$w/p" "$out/easystroke_${new}_${arch}.deb"
rm -rf "$w"
