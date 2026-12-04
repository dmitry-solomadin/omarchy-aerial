# Aerial

An Apple TV style screensaver for [Omarchy](https://omarchy.org). Slow 4K aerial footage
replaces the terminal text effects, with a clock and Apple's location captions, and keeps
playing on the lock screen. A window lets you choose what plays, and follows your theme.

![The Aerial window](preview.png)

## Install

Needs `mpv`, `python3`, `ffmpeg`, `socat` and `jq`, plus `qt6-multimedia` for the lock screen.

Add Aerial from the Omarchy plugin marketplace, or run:

```bash
omarchy plugin add https://github.com/dmitry-solomadin/omarchy-aerial --enable
```

Then open **Aerial** from the launcher and press **Set up**. That makes Aerial your
screensaver and lock screen, and adds `Super+Alt+A` to open the window. Download a few
clips and you're done.

After updating Aerial, run its `install` once to bring the lock screen up to date:

```bash
~/.config/omarchy/plugins/io.github.dmitry-solomadin.aerial/install
```

To remove it, run `uninstall` from the same folder. It puts back your previous screensaver
and lock screen, removes the shortcut and the plugin, and keeps downloaded clips.

## Using it

Browse Apple's catalogue, download the clips you want, and choose to cycle through them
or loop one. Changes apply the next time the screensaver starts.

**Lock screen.** Only a lock screen can draw while the session is locked, so Aerial has its
own: Omarchy's lock with your clips playing behind it. The password field appears when you
press a key or move the mouse, and the display turns off after 30 minutes. If you use
[Lock Screen Explorer](https://github.com/SirJul1337/omarchy-lock-explorer), you can pick it
instead, and it loops one clip in your design. Turning off **Clips on the lock screen** goes
back to the lock you had before.

Aerial's lock is a copy of Omarchy's with additions only, so it gets Omarchy's lock fixes
only when this project picks them up. If an Omarchy update stops it loading, Aerial switches
back to Omarchy's lock and tells you. If you ever can't unlock, press `Ctrl+Alt+F2`, log in,
and run:

```bash
~/.local/bin/aerial lock-screen recover
```

## Command line

```bash
aerial start force             # start the screensaver now
aerial fetch --budget 20G      # download clips up to a total size, or --all for about 50 GB
aerial status
aerial lock-screen use aerial  # or explorer, omarchy
```

Settings are in `~/.config/aerial/aerial.conf`, and clips in `~/.local/share/aerial/videos`.
Any other video you put there joins the rotation.

## How it works

Omarchy's idle service starts `omarchy-launch-screensaver` through a login shell. Setup
puts a small shim of that name first on the login `PATH`, in one marked block in
`~/.bash_profile`, and changes nothing under `/usr`. The player is mpv with its own config,
in a window classed `org.omarchy.screensaver`, so Omarchy's idle timers, window rules and
screensaver toggle keep working. With no clips or no mpv, the stock screensaver runs.

## Clips

The catalogue and clips come from Apple's public CDN. They're Apple's copyrighted footage,
downloaded to your machine and not part of this project, so don't redistribute them.
Nothing reaches the network until you open the window or start a download.
`sylvan.apple.com` uses Apple's own root certificate, which is bundled in `certs/` and
trusted for that host only.

## Development

```text
qml/            the plugin: service, window and store, with its rules in Library.js
bin/aerial      the command: starts the screensaver, sets up, switches lock screens
lib/            the fetcher, the only code that touches the network
mpv/            the player's own mpv profile and overlay script
lock/           Aerial's lock screen, a plugin of its own (plugin.json), copied into place at setup
tests/          regression tests
```

To work on it, clone the repo and run `./install`, which links the folder as the plugin.
After changing QML, run `omarchy restart shell`.

- `bin/test` runs the regression tests, without opening windows or using the network.
- `tests/render/run <folder>` saves pictures of the window in each state, rendered offscreen.
- `tests/lock-session/run` takes the lock screen through real locks with a throwaway password,
  inside a private nested Hyprland. It takes about ten minutes.

A running window can be read and driven without key presses:

```bash
omarchy-shell io.github.dmitry-solomadin.aerial dump ""
omarchy-shell io.github.dmitry-solomadin.aerial activate startScreensaver
```
