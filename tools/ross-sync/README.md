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

## Drop files and folders on Ross Sync (1.4.0)

Drag files or folders (from the file manager or the desktop) and drop them on the Ross Sync window: they go up to
Google Drive. Ross Sync asks where on Drive they go (My Drive, or a folder in it) and whether to **keep them in sync
both ways** (ticked to begin with) or just put a copy there, once (untick it). Single files can be kept in sync too.

**Already on Drive?** If something of the same name is already in that Drive folder, Ross Sync says so and shows,
file by file, what's different: *only here*, *newer here*, *newer on Drive*, *the same*, and *only on Drive* (left as it
is). Tick the ones to upload (the new and newer ones here are ticked to begin with; Tick All, Tick None and Only New
and Newer Here help) and press **Upload Ticked**: just those go up, each replacing the one on Drive (Drive keeps the
old one in the file's versions). **Sync Both Ways Instead** puts the two together and keeps them in sync; **Back**
lets you choose another name or place.

## Add from This Computer (1.3.0)

**Add from This Computer…** puts a folder that's on this computer (anywhere: `~/Documents/Novel`, say) on Google Drive
and keeps the two in sync both ways, newer over older. Choose the folder, then where it goes on Drive (My Drive, or a
folder in it) and what it's called there (its own name, to begin with). The folder stays where it is here. If
something of that name is already in that Drive folder, Ross Sync asks first: syncing with it puts the two together
(anything in only one goes to the other; where a file is in both, the newer wins and the older is kept as a copy).

A folder inside the Ross Sync home folder (`~/Google Drive`) is already laid out as on Drive, so it's added with
**Add from Google Drive** instead; a folder already synced (or holding one that is) isn't added twice.

## Pausing one folder (1.2.0)

Each folder (or file) in the list has its own **Pause**: it stops syncing just that one, and the others go on. Its
files stay as they are, here and on Drive. **Resume** sets it going again at once. A paused folder stays paused
after a restart. (The **Pause** at the bottom still pauses everything.)

When a folder **couldn't sync**, the reason is now given in plain words with the file it concerns, for example
“Pynter Bender.epub”: Google has flagged this file as malware or spam, instead of the last line of Google's
technical reply. Click **⚠ Couldn't sync** for the whole record.
