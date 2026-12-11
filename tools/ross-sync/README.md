# Ross Sync

Simple two-way Google Drive sync for Linux. Tick the Drive folders or files to keep the same on this computer (or,
rarely, the whole Drive); Ross Sync keeps them in sync both ways, newer over older, under one home folder
(`~/Google Drive`, laid out as on Drive). A file changed on both sides between syncs keeps the newer version and
saves the older beside it (`name.older copy1.docx`). Files deleted on Drive go to Drive's bin; files removed or
replaced on this computer by a sync are kept in `~/.local/share/ross-sync/Kept copies`.

**Add from Google Drive** has a search box: type a name or part of one and press Enter to find it anywhere on your
Drive (the first search reads all of Drive; the next ones are quick); tick what you want, then empty the box to go back
to the folders. What's ticked stays ticked either way. Scroll bars are big, and a finger drags the lists along.

The syncing is rclone's `bisync`, with rclone bundled in the package. Packages: the release "ross-sync" of this
repository (`.github/workflows/ross-sync.yml`), amd64 and arm64.

- `ross_sync.py` the program (Python 3, PyQt6)
- `build-deb.sh ARCH RCLONE OUT` the package
- `test_engine.py` the syncing, tested with a folder standing in for Drive
