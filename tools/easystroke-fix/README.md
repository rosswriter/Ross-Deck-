# easystroke-fix

Easystroke stops on Ubuntu 26.04 at its first icon:

    Failed to load /usr/share/icons/Yaru/16x16/status/image-missing.png: IO error: No child processes (os error 10) "bwrap" ...
    Bail out! Gtk:ERROR:../../../gtk/gtkiconhelper.c:495:ensure_surface_for_gicon: assertion failed

GTK's image loading now uses glycin: each picture is decoded by a helper process that GTK waits for. Easystroke calls
`signal(SIGCHLD, SIG_IGN)` (main.cc) so its gesture commands never linger, which also makes the kernel discard the
helper before GTK can wait for it.

`easystroke-fix.so` is loaded through `/etc/ld.so.preload` but acts only in a program named `easystroke`. There it
replaces that SIG_IGN with a handler that reaps only the processes Easystroke's own code forks, so its commands still
never linger and GTK's helpers are left alone. In every other program it does nothing.

Install: `sudo apt install ./easystroke-fix_1.0_arm64.deb` (tablets) or `..._amd64.deb` (PCs). Removing the package
takes its line out of `/etc/ld.so.preload` again.

Build: `gcc -O2 -fPIC -shared -o easystroke-fix.so easystroke-fix.c -ldl`
