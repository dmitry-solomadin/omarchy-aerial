# Aerial

An Apple TV style aerial video screensaver for [Omarchy](https://omarchy.org). It
replaces the terminal text effects with slow 4K footage, a clock, and Apple's
location captions, and it comes with a window for choosing what plays. The window
is a shell plugin, so it follows your theme, fonts and scaling live.

## Install

Requires Omarchy's Quickshell-based shell, `mpv`, `python3`, `ffmpeg`, `socat` and `jq`.
Aerial's lock screen also needs `qt6-multimedia`, and without it your lock screen is left
as it is.

From the Omarchy plugin marketplace, or with the same command it runs, then the setup
step that makes Aerial the screensaver:

```bash
omarchy plugin add https://github.com/dmitry-solomadin/omarchy-aerial
~/.config/omarchy/plugins/io.github.dmitry-solomadin.aerial/install
```

Or from a clone kept wherever you like, which links that folder as the plugin:

```bash
git clone https://github.com/dmitry-solomadin/omarchy-aerial
cd omarchy-aerial
./install
```

`install` makes Aerial the Omarchy screensaver and lock screen, and adds the shortcuts.
Then open the window to download some clips. Run it again after updating Aerial.

To remove it, run `uninstall` from the same folder. It puts back the screensaver and the
lock screen you had, removes the shortcuts and the plugin, and keeps downloaded clips:

```bash
~/.config/omarchy/plugins/io.github.dmitry-solomadin.aerial/uninstall
```

| Shortcut | |
|---|---|
| `Super+Alt+A` | Open the Aerial window, also in the launcher as **Aerial** |
| `Super+Alt+Z` | Start the screensaver now |

## The window

Browse Apple's catalogue, download or delete individual clips, and choose between
cycling through what's downloaded or looping one clip. It opens as a floating window,
since it's a quick stop rather than somewhere to stay. Downloads carry on after it closes. Changes save on their own and apply the next time the screensaver starts.

## On the lock screen

Only a lock screen may draw while the session is locked, so the screensaver can't play
over one. Installing switches to Aerial's own lock screen instead: Omarchy's, with your
clips carrying on behind it as your settings say. The password field appears when you
touch a key or the mouse. It needs `qt6-multimedia`, and without it your lock screen is
left as it is.

If you have [Lock Screen Explorer](https://github.com/SirJul1337/omarchy-lock-explorer),
the window lets you choose between it and Aerial's. Explorer loops one clip in your design,
if it can show video, and its settings are kept when you switch away and back. A switch turns clips on the lock screen off altogether, which goes
back to the lock screen you had before, and installing again leaves it off. Switching
never happens while locked.

Aerial's lock screen is Omarchy's own code, with additions only: `tests/test_lock_clone.py`
fails if an authentication line differs from the original. If a clip can't play, it shows
your wallpaper and the password field as usual. The display turns off after 30 minutes
rather than Omarchy's 5 seconds. Until then it keeps playing, and using the GPU.

It's a copy of Omarchy's, so it doesn't get Omarchy's fixes to the lock screen until this
project takes them. If an Omarchy update stops it loading, Aerial switches back to Omarchy's
lock and tells you, and running `aerial install` again once Aerial is updated switches it
back. Uninstalling returns you to the lock you had before.

### If a lock screen goes wrong

Switch to another terminal with `Ctrl+Alt+F2`, log in, and run this. It puts Omarchy's lock
screen back and restarts the shell:

```bash
~/.local/bin/aerial lock-screen recover
```

## From the command line

```bash
aerial fetch --budget 20G     # download clips up to a total size, or --all for 50 GB
aerial start force            # start it now, any key or mouse movement ends it
aerial status
aerial lock-screen use aerial  # or omarchy, explorer
```

The clock's 12 or 24 hours follows Omarchy's language setting, as its own panels do.

Settings are in `~/.config/aerial/aerial.conf`, which keeps any comments you add. Clips
are in `~/.local/share/aerial/videos`, and any other video you put there joins the
rotation, without captions.

The window checks Apple's catalogue when it first opens each session if the copy here
is over a week old. It fetches missing thumbnails at the same time. Nothing reaches the
network while the window has never been opened, or unless you start a download.

## How it fits into Omarchy

Omarchy's idle service runs `omarchy-launch-screensaver` through a login shell, and
tracks the screensaver by its window class. Aerial keeps that contract rather than
replacing the idle service:

- A small shim named `omarchy-launch-screensaver` goes first on the login shell `PATH`,
  using one marked block in `~/.bash_profile`. No file under `/usr` is changed.
- The player is an mpv window with the class `org.omarchy.screensaver`, so the stock
  window rules, idle timers, and the `pkill` in `omarchy-system-lock` all work unchanged.
  The Omarchy screensaver toggle still applies.
- With no clips, without mpv, or if no window opens, it falls back to the stock screensaver.

mpv runs with its own config directory, `mpv/`, so your `~/.config/mpv` is neither read
nor affected.

## Clips

The catalogue and clips come from Apple's public CDN. They are Apple's copyrighted
footage, downloaded to this machine and not part of this project. Apple's published
license terms don't grant permission for this use, so don't redistribute them.

`sylvan.apple.com` chains to Apple's own root certificate, which is not in the system
trust store. `certs/apple-root-ca.pem` is that root, and the fetcher trusts it for that
host only. Certificate verification stays on.

The clips are 4K HEVC at 240 fps with temporal layers, and mpv drops the top layer to
play them at 120 fps. Transitions are a dip to black, since a true crossfade would need
a second decoder running.

## Development

```text
qml/            the shell plugin: Service, window, store, and the rules in Library.js
bin/aerial      the command: starts the screensaver, installs, and runs the fetcher
lib/            the fetcher, the only code that touches the network
mpv/            the player's isolated mpv profile and overlay script
lock/           Aerial's lock screen, a plugin of its own whose manifest is plugin.json, copied into place at install
tests/          regression tests, and render/ to picture the window
```

`bin/test` runs the regression tests. None of them open a window or need the network.

`tests/lock-session/run` takes the lock through a real lock and unlock, with a throwaway
password, inside a private nested Hyprland that can't reach your session. It also drives
the chooser through Omarchy's own shell and plugin registry there. It takes about ten
minutes, and it's safe to run while you're locked or using the machine. Add
`--only soak` to watch memory over a few hundred clip changes.

After changing QML, run `omarchy restart shell` to see it live. Saving doesn't reliably
reach a plugin linked into the plugins folder, and the store is a singleton that lasts
as long as the shell does.

`tests/render/run <folder>` saves pictures of the real window in each state and reports
hover behavior, offscreen with Omarchy's real kit and the current theme, in a throwaway
home. Its pointer events go to that offscreen window and can't reach the desktop.

A running window can be read and pressed as text, without sending key presses:

```bash
omarchy-shell io.github.dmitry-solomadin.aerial status
omarchy-shell io.github.dmitry-solomadin.aerial dump ""
omarchy-shell io.github.dmitry-solomadin.aerial activate startScreensaver
omarchy-shell io.github.dmitry-solomadin.aerial choose modeChoice one
```
