# VLC AppImage (ARM64)

VLC for ARM64 Linux (Debian 13 and newer) as one file you can keep anywhere and run, made from Debian 13's own
VLC packages by `build.sh` on GitHub's ARM64 runners (`.github/workflows/vlc-appimage.yml`). Network shares
(`smb://…`) open in it, as the Samba plugin comes along.

Download `VLC-…-aarch64.AppImage` from the release **vlc-appimage**, then:

    chmod +x VLC-*-aarch64.AppImage
    ./VLC-*-aarch64.AppImage

If it says FUSE is missing, either `sudo apt install fuse3` or run it as
`./VLC-*-aarch64.AppImage --appimage-extract-and-run`.

VLC is free software (GPL-2.0-or-later); its source is Debian's `vlc` package.
