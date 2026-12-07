# Espanso for RossDesk (ARM64, X11)

- `source/`: espanso 2.4.1 (dev branch, github.com/espanso/espanso, GPL-3) as given, without its Windows/macOS
  wxWidgets archive, CI files and images (Linux builds use the system's wxWidgets).
- `rossdesk/espanso.init`: `/etc/init.d/espanso` (start, stop, restart, status, register, unregister), for
  systems without systemd. Runs espanso "unmanaged" as the desktop user on display :0.
- `rossdesk/build.sh deb|appimage`: builds in the current system; `rossdesk/AppRun`: the AppImage's launcher,
  with `install-service` / `uninstall-service`.
- Built, tested and published by `.github/workflows/espanso.yml` as the release "espanso".
