# RossDesk

A copy of [DroidDeck](https://github.com/Droid-Deck/DroidDeck) (GPL-3.0) kept by Jacob Ross, to be made into a
Linux desktop for Android tablets that stays out of Steam's way: the desktop as the only mode, Steam never started by
itself, no "Return to Gaming Mode".

All credit for the runtime, the desktop and the rest belongs to DroidDeck's developers. This copy is not affiliated
with them or with Valve, and its changes are not DroidDeck's: report problems with this copy here, not to them.

## Where it stands

1. Imported DroidDeck's source at upstream commit `8b3cc7e` (3 December 2026), without the release notes'
   animations (`docs/releases/media`, which the build doesn't use).
2. GitHub Actions builds only the app (`.github/workflows/build.yml`), signed with the repository's test key
   (as DroidDeck's own pull-request builds are), not with a release key. DroidDeck's release, signing, publishing and
   announcement workflows need DroidDeck's own keys, so they are kept for reference in `.github/upstream-workflows/`
   and do not run here. The build's check of DroidDeck's contribution policy (no AI-assisted commits) is not run
   either: changes here are made with Claude's help and say so, and are not offered back to DroidDeck.

## Licence

GPL-3.0, as DroidDeck: see `LICENSE`. The source of every build is this repository.
