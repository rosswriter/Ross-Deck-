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
3. Steam stays out of the way:
   - Steam is never started by itself. "Open at launch" offers only Never or Desktop, and is Desktop unless you set
     it to Never (an old setting of Steam opens the desktop too). Steam still runs when you choose it.
   - Leaving the desktop never starts Steam's Big Picture ("gaming mode"), however the desktop ended.
   - The desktop's "Return to Gaming Mode" and Steam icons are gone. "Log Out" goes back to RossDesk's sign-in, to
     choose a desktop again (so does logging out from a desktop's own menu); "Quit to Android" goes to Android's home
     screen. Both are on the desktop and in the menu.
4. The app is called RossDesk and every push to `main` publishes it as a release, `RossDesk.apk`, under its own
   package name (`com.rossdesk.launcher`), so it installs beside DroidDeck rather than over it. Its Linux files are
   its own too: it downloads and sets up the desktop afresh on first start.
5. Signing in. Opening the desktop shows a sign-in screen: a name (jacob to start with), a password if you set one,
   and the desktop, KDE Plasma or LXQt. "Show this screen when RossDesk opens" can be turned off; tapping Desktop in
   the app always shows it.
   - The name: in the usual mode (with proot) the desktop never really ran as root. It runs as the app's own
     Android user, which DroidDeck names "root" with the home /root. RossDesk names that user after you instead,
     with the home /home/NAME (made the first time, with copies of the folders you had in /root). sudo works as
     before, without a password. Signing in as root gives DroidDeck's old way back.
   - The password only guards the sign-in screen; "passwd" in a terminal sets the Linux one.
   - "Run without proot (experimental)" is off unless you turn it on (DroidDeck has it on): without proot, Linux
     reports everyone as root, so the signed-in name can't apply.
   - MATE, Xfce and Cinnamon are X11 desktops, on RossDesk's own X server: Termux:X11's (GPL-3; its library "lorie" from the
     commit in `tools/x11/lorie.env`, adapted by `tools/x11/patch_lorie.py` and built by
     `.github/workflows/x11-lorie.yml` into `app/libs/lorie.aar`). The app starts the X server with the session and
     shows it in a window of its own, "RossDesk X11", with Termux:X11's touch, keyboard, clipboard and display
     settings; Linux sees it as display :0. On a large screen the X screen starts at half the tablet's resolution
     (Termux:X11's "scaled" 200%), which you can change in its settings. The first time you choose MATE or Xfce, a
     terminal on the X server installs it with apt, and it starts when that closes. Cinnamon runs its software-rendering
     session (cinnamon2d), on Mesa's llvmpipe. The first time each starts, its keyboard layout is set from Android's
     language and region (en_GB: the UK layout), in the desktop's own keyboard settings. The sign-in screen's Text
     size (As set in the desktop, Large 120 dpi, Extra large 144 dpi) is set at every start. (An earlier Xfce and Cinnamon on
     Xwayland, in the Wayland window, were too slow and were dropped.)
   - IceWM (X11) is the fastest and plainest of them: a window manager with a taskbar and a menu of the installed
     programs. The first time you choose it, the installer adds IceWM, Nitrogen (to choose the wallpaper: "Wallpaper"
     in IceWM's menu, brought back at every start by `~/.icewm/startup`), and a light file manager, terminal, editor
     and picture viewer. Text size from the sign-in screen is set as the X resource `Xft.dpi`.
   - LXQt runs on labwc, as DroidDeck's own desktop did before KDE. The first time you choose it, it isn't
     installed yet: you get Plasma with a terminal installing LXQt with apt (from Ubuntu's own packages); sign in
     again afterwards.
   - Mouse gestures: the X11 desktops use Easystroke. KDE Plasma and LXQt get the mouse through the app's own
     display, so Linux has no mouse device there; instead the display lends the right button to WeazyStroke
     (1.2.0 or later) over `/run/droiddeck/rossdesk-gestures` (`rossdesk_gestures.c`). A stroke runs its action; a
     click, or a press held still, goes to the desktop as usual. `rossdesk-gestures` starts it on both desktops when
     it is installed, after bringing in the gestures from Easystroke.

## Licence

GPL-3.0, as DroidDeck: see `LICENSE`. The source of every build is this repository. The X server in
`app/libs/lorie.aar` is Termux:X11's (GPL-3.0, github.com/termux/termux-x11); its patched source is published beside
it, in this repository's release `x11-lorie-<commit>`.
