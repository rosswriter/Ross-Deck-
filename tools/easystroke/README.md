# Easystroke, with the fix built in

Ubuntu 26.04's own `easystroke` package, with `easystroke-fix` built in: one package to install, nothing else.

Since GTK's icon loading moved to glycin (Ubuntu 26.04), every icon is decoded by a helper process that GTK waits
for. Easystroke tells Linux to throw its finished child processes away, so the helper is gone before GTK can wait
for it ("No child processes"), the icon fails, and GTK stops Easystroke at once. `easystroke-fix.c` is a small
library that keeps Easystroke's own gesture commands from lingering while leaving the image helpers for GTK.

In this package `/usr/bin/easystroke` starts the real program (`/usr/lib/easystroke/easystroke.bin`) with the fix
loaded into it alone; the programs its gestures start don't get it. It replaces the separate `easystroke-fix`
package (and its line in `/etc/ld.so.preload`). The version is Ubuntu's with `+ross1` on the end.

- `easystroke-fix.c` the fix
- `repack.sh STOCK.deb FIX.so OUT` the package, made from Ubuntu's
- `.github/workflows/easystroke.yml` builds AMD64 and ARM64, checks that Ubuntu's stops and this one keeps running,
  and publishes the release "easystroke"
