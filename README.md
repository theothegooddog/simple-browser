# Simple Browser

<img src="build_assets/icon.png" width="128" alt="Simple Browser icon">

A tabbed web browser for macOS, written in Python with PyQt6 and Qt WebEngine (Chromium).

## Features

- Tabs, with session restore and reopening closed tabs
- 12 themes, including Winter, Frost, Holly, Dracula and Nord
- Snow over the toolbar, and over websites too if you want it
- Bookmarks bar, history, downloads, find in page and zoom
- Persistent logins, plus a cookie manager
- Basic blocking of common ad and tracker domains
- Dark mode for websites
- Background tabs freeze after 5 minutes and free their memory after 30

## Download

Get the zip from the [latest release](https://github.com/theothegooddog/simple-browser/releases/latest),
unzip it and move Simple Browser to your Applications folder. It needs macOS 13 or later and is built for
Intel Macs. It should run on Apple silicon through Rosetta, but that hasn't been tested.

The app isn't notarized by Apple, so macOS blocks it the first time. If you trust it, try to open it once,
then go to System Settings > Privacy & Security and click **Open Anyway**.

## Run from source

You need macOS and Python 3.

```bash
git clone https://github.com/theothegooddog/simple-browser.git
cd simple-browser
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python browser.py
```

## Build the Mac app

After the steps above, run:

```bash
./build.sh
```

The app is written to `dist/Simple Browser.app`. It is not notarized by Apple.

## Shortcuts

| Keys | Action |
| --- | --- |
| ⌘T / ⌘W | New tab / close tab |
| ⇧⌘T | Reopen closed tab |
| ⌘L | Focus the address bar |
| ⌘D | Bookmark this page |
| ⌘Y | History |
| ⌘F | Find in page |
| ⌘= / ⌘- / ⌘0 | Zoom in / out / reset |
| ⌃Tab / ⌃⇧Tab | Next / previous tab |

## Your data

Settings, bookmarks, history and cookies are stored on your Mac in
`~/Library/Application Support/Simple Browser`. Searches go to DuckDuckGo, and the new tab
page loads bookmark icons from DuckDuckGo's icon service.

## License

Copyright (C) 2026 [Theo The Dog](https://github.com/theothegooddog)

Simple Browser is free software under the [GNU General Public License](LICENSE), version 3 or later.
You can use, change and share it. If you share it or your own version, keep the copyright notice, say what
you changed, offer the source code and use the same license. It comes with no warranty.

It uses [PyQt6](https://www.riverbankcomputing.com/software/pyqt/) (GPL v3) and [Qt](https://www.qt.io/),
including Qt WebEngine, which is based on Chromium. Those parts keep their own licenses.
