# Copyright (C) 2026 Theo The Dog (github.com/theothegooddog)
# SPDX-License-Identifier: GPL-3.0-or-later
"""A simple tabbed web browser built on PyQt6 + Qt WebEngine (Chromium).

Features: tabs, themes, persistent cookies/logins, cookie manager, bookmarks bar,
history, downloads, find-in-page, zoom, ad blocking, forced dark pages and
session restore. Everything is stored in ~/Library/Application Support/Simple Browser.
"""
import ctypes
import ctypes.util
import html
import json
import math
import random
import re
import shutil
import sys
import time
import traceback
from pathlib import Path

from PyQt6 import sip
from PyQt6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, QStringListModel, Qt, QTimer, QUrl
from PyQt6.QtGui import (QAction, QActionGroup, QColor, QDesktopServices, QIcon, QKeySequence, QPainter,
                         QPainterPath, QPen, QPixmap, QShortcut)
from PyQt6.QtNetwork import QNetworkCookie
from PyQt6.QtWebEngineCore import (QWebEnginePage, QWebEngineProfile, QWebEngineScript, QWebEngineSettings,
                                   QWebEngineUrlRequestInterceptor)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (QApplication, QCheckBox, QCompleter, QDialog, QFileDialog, QHBoxLayout, QLabel,
                             QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox, QProgressBar,
                             QPushButton, QSizePolicy, QStackedWidget, QTabBar, QToolBar, QToolButton, QTreeWidget,
                             QTreeWidgetItem, QVBoxLayout, QWidget)

DATA = Path.home() / "Library" / "Application Support" / "Simple Browser"
OLD_DATA = Path(__file__).resolve().parent / "data"  # where versions before the .app kept their data
SETTINGS = DATA / "settings.json"
SEARCH = "https://duckduckgo.com/?q="
NEWTAB = QUrl("about:blank")
ROLE = Qt.ItemDataRole.UserRole

# accent and accent2 are the two ends of every gradient in the UI
THEMES = {
    "Winter":    dict(bg="#0b1526", surface="#14233b", hover="#1d3152", text="#e8f1ff", muted="#8fa6c4", accent="#6cc4ff", accent2="#a78bfa", border="#2a3d5c"),
    "Frost":     dict(bg="#dde9f5", surface="#f6faff", hover="#d0e1f2", text="#1b2a3a", muted="#5f7488", accent="#2f86d6", accent2="#7b61ff", border="#c3d6ea"),
    "Holly":     dict(bg="#170d10", surface="#26151a", hover="#361e25", text="#fbeff1", muted="#c39aa3", accent="#e5485d", accent2="#3fb56f", border="#472930"),
    "Light":     dict(bg="#e9e9ee", surface="#ffffff", hover="#dcdce2", text="#1d1d1f", muted="#6e6e73", accent="#0a84ff", accent2="#5e5ce6", border="#d2d2d7"),
    "Dark":      dict(bg="#1b1c1f", surface="#2b2d31", hover="#34363b", text="#ececf1", muted="#9a9aa2", accent="#4c9bff", accent2="#9d7bff", border="#3a3c42"),
    "Midnight":  dict(bg="#010409", surface="#161b22", hover="#21262d", text="#e6edf3", muted="#8b949e", accent="#58a6ff", accent2="#3fb9a8", border="#30363d"),
    "Dracula":   dict(bg="#191a21", surface="#282a36", hover="#343746", text="#f8f8f2", muted="#a0a4c0", accent="#bd93f9", accent2="#ff79c6", border="#44475a"),
    "Nord":      dict(bg="#272c36", surface="#3b4252", hover="#434c5e", text="#eceff4", muted="#a5adba", accent="#88c0d0", accent2="#b48ead", border="#4c566a"),
    "Rosé Pine": dict(bg="#191724", surface="#26233a", hover="#2f2b45", text="#e0def4", muted="#908caa", accent="#ebbcba", accent2="#c4a7e7", border="#403d52"),
    "Forest":    dict(bg="#151d19", surface="#232f29", hover="#2c3a33", text="#e3efe6", muted="#93a89a", accent="#6fcf97", accent2="#d4c26a", border="#34453c"),
    "Solarized": dict(bg="#eee8d5", surface="#fdf6e3", hover="#e4ddc8", text="#586e75", muted="#93a1a1", accent="#268bd2", accent2="#2aa198", border="#d6cfb8"),
    "Sunset":    dict(bg="#ffe9dc", surface="#fffaf6", hover="#ffdcc8", text="#3b2a22", muted="#8a6f61", accent="#ff7a45", accent2="#e8467c", border="#f1d3c0"),
}

AD_DOMAINS = frozenset(("doubleclick.net", "googlesyndication.com", "googleadservices.com", "google-analytics.com",
              "adservice.google.com", "amazon-adsystem.com", "adnxs.com", "taboola.com", "outbrain.com",
              "criteo.com", "scorecardresearch.com", "ads-twitter.com", "hotjar.com", "moatads.com"))
FREEZE_AFTER_MS = 5 * 60 * 1000     # background tabs stop running scripts after 5 minutes
DISCARD_AFTER_MS = 30 * 60 * 1000   # and give their memory back after 30 (they reload when you return)

DEFAULTS = {
    "theme": "Dark",
    "force_dark": False,
    "adblock": True,
    "block_third_party_cookies": False,
    "restore_session": True,
    "snow": True,           # snow over the toolbar and new tab page
    "snow_pages": False,    # snow over every website too
    "session": [],
    "bookmarks": [
        {"title": "DuckDuckGo", "url": "https://duckduckgo.com/"},
        {"title": "YouTube", "url": "https://www.youtube.com/"},
        {"title": "Wikipedia", "url": "https://en.wikipedia.org/"},
        {"title": "GitHub", "url": "https://github.com/"},
    ],
    "history": [],
}


def load_settings():
    try:
        saved = json.loads(SETTINGS.read_text())
    except (OSError, ValueError):
        saved = {}
    return {**json.loads(json.dumps(DEFAULTS)), **saved}


def to_url(text):
    text = text.strip()
    if re.match(r"^[a-zA-Z][\w+.-]*://", text) or text.startswith(("about:", "file:", "data:")):
        return QUrl(text)
    if re.match(r"^(localhost|127\.0\.0\.1)(:\d+)?(/|$)", text):
        return QUrl("http://" + text)
    if " " in text or not re.search(r"\.[a-zA-Z]{2,}(:\d+)?(/|$)", text):
        return QUrl(SEARCH + QUrl.toPercentEncoding(text).data().decode())
    return QUrl("https://" + text)


def is_newtab(url):
    return url.isEmpty() or url.scheme() in ("about", "data")


def mix(a, b, t):
    """Blend two hex colors; t=0 gives a, t=1 gives b."""
    a, b = QColor(a), QColor(b)
    return QColor(round(a.red() + (b.red() - a.red()) * t), round(a.green() + (b.green() - a.green()) * t),
                  round(a.blue() + (b.blue() - a.blue()) * t)).name()


def is_light(t):
    return QColor(t["bg"]).lightness() > 150


def snow_color(t):
    # white snow vanishes on light themes, so tint it with the accent there
    return mix(t["accent"], "#ffffff", 0.35) if is_light(t) else "#ffffff"


def _lines(*polylines):
    path = QPainterPath()
    for pts in polylines:
        path.moveTo(*pts[0])
        for pt in pts[1:]:
            path.lineTo(*pt)
    return path


def icon_path(name):
    """Line icons on a 24x24 grid, drawn with a 2px round stroke."""
    if name == "back":
        return _lines([(19, 12), (5, 12)], [(11.5, 18.5), (5, 12), (11.5, 5.5)])
    if name == "forward":
        return _lines([(5, 12), (19, 12)], [(12.5, 5.5), (19, 12), (12.5, 18.5)])
    if name == "close":
        return _lines([(6.5, 6.5), (17.5, 17.5)], [(17.5, 6.5), (6.5, 17.5)])
    if name == "plus":
        return _lines([(12, 5), (12, 19)], [(5, 12), (19, 12)])
    if name == "menu":
        return _lines([(4, 7), (20, 7)], [(4, 12), (20, 12)], [(4, 17), (20, 17)])
    if name == "up":
        return _lines([(6, 15), (12, 9), (18, 15)])
    if name == "down":
        return _lines([(6, 9), (12, 15), (18, 9)])
    if name == "home":
        return _lines([(3, 10.5), (12, 3.5), (21, 10.5)], [(5.5, 9), (5.5, 20), (18.5, 20), (18.5, 9)],
                      [(10, 20), (10, 14.5), (14, 14.5), (14, 20)])
    if name == "reload":
        path = QPainterPath()
        rect = QRectF(4, 4, 16, 16)
        path.arcMoveTo(rect, 15)
        path.arcTo(rect, 15, -290)  # clockwise, leaving a gap at the top right
        end = math.radians(85)
        tip = (12 + 8 * math.cos(end), 12 - 8 * math.sin(end))
        along, across = (math.sin(end), math.cos(end)), (-math.cos(end), math.sin(end))
        back = (tip[0] - 3.2 * along[0], tip[1] - 3.2 * along[1])
        path.addPath(_lines([(back[0] + 2.8 * across[0], back[1] + 2.8 * across[1]), tip,
                             (back[0] - 2.8 * across[0], back[1] - 2.8 * across[1])]))
        return path
    if name == "search":
        path = QPainterPath()
        path.addEllipse(QPointF(10.5, 10.5), 6.5, 6.5)
        path.addPath(_lines([(15.5, 15.5), (20.5, 20.5)]))  # addPath, not +: + merges into one filled outline
        return path
    if name == "star":
        pts = [(12 + (9.5 if k % 2 == 0 else 4.2) * math.cos(-math.pi / 2 + k * math.pi / 5),
                12.8 + (9.5 if k % 2 == 0 else 4.2) * math.sin(-math.pi / 2 + k * math.pi / 5)) for k in range(10)]
        path = _lines(pts)
        path.closeSubpath()
        return path
    if name == "snow":
        arms = []
        for k in range(6):
            a = k * math.pi / 3
            dx, dy = math.cos(a), math.sin(a)
            arms.append([(12, 12), (12 + 9 * dx, 12 + 9 * dy)])
            for side in (-1, 1):
                b = a + side * 0.75
                arms.append([(12 + 5.5 * dx, 12 + 5.5 * dy), (12 + 5.5 * dx + 3 * math.cos(b), 12 + 5.5 * dy + 3 * math.sin(b))])
        return _lines(*arms)
    raise KeyError(name)


def vector_icon(name, color, disabled=None, filled=False):
    icon = QIcon()
    for mode, c in ((QIcon.Mode.Normal, color), (QIcon.Mode.Disabled, disabled or color)):
        pix = QPixmap(48, 48)
        pix.setDevicePixelRatio(2)  # 24x24 logical, sharp on Retina
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        qc = QColor(c)
        if mode == QIcon.Mode.Disabled:
            qc.setAlpha(90)
        p.setPen(QPen(qc, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(qc if filled else Qt.BrushStyle.NoBrush)
        p.drawPath(icon_path(name))
        p.end()
        icon.addPixmap(pix, mode)
    return icon


def swatch_icon(t):
    pix = QPixmap(32, 32)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QColor(t["border"]))
    p.setBrush(QColor(t["surface"]))
    p.drawEllipse(QRectF(2, 2, 28, 28))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(t["accent"]))
    p.drawPie(QRectF(2, 2, 28, 28), 90 * 16, 90 * 16)
    p.setBrush(QColor(t["accent2"]))
    p.drawPie(QRectF(2, 2, 28, 28), 180 * 16, 90 * 16)
    p.end()
    return QIcon(pix)


def stylesheet(t):
    on_accent = "#111111" if QColor(t["accent"]).lightness() > 160 else "#ffffff"
    hgrad = "qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {}, stop:1 {})".format
    vgrad = "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {}, stop:1 {})".format
    accents = hgrad(t["accent"], t["accent2"])
    return f"""
    QMainWindow, QDialog {{ background: {t['bg']}; color: {t['text']}; }}
    #tabrow {{ background: {hgrad(mix(t['bg'], t['accent'], .16), mix(t['bg'], t['accent2'], .16))}; }}
    QToolBar {{ background: {t['surface']}; border: none; padding: 5px 8px; spacing: 3px; }}
    QToolBar#navbar {{ background: {vgrad(mix(t['surface'], t['accent'], .07), t['surface'])}; }}
    QToolBar#bookmarks {{ padding: 0 8px 5px 8px; background: {vgrad(t['surface'], mix(t['surface'], t['bg'], .3))}; }}
    QToolBar#findbar {{ border-top: 1px solid {t['border']}; }}
    QToolButton {{ color: {t['text']}; background: transparent; border: none; border-radius: 9px; padding: 5px 7px; }}
    QToolBar#bookmarks QToolButton {{ font-size: 12px; padding: 3px 9px; color: {t['muted']}; }}
    QToolButton:hover, QToolBar#bookmarks QToolButton:hover {{
        background: {hgrad(mix(t['surface'], t['accent'], .18), mix(t['surface'], t['accent2'], .18))}; color: {t['text']}; }}
    QToolButton:pressed {{ background: {hgrad(mix(t['surface'], t['accent'], .3), mix(t['surface'], t['accent2'], .3))}; }}
    QToolButton::menu-indicator {{ image: none; width: 0; }}
    #newtab {{ margin-top: 6px; }}
    #tabclose {{ padding: 2px; border-radius: 6px; }}
    #tabclose:hover {{ background: {t['border']}; }}
    QLineEdit {{ background: {t['bg']}; color: {t['text']}; border: 1px solid {t['border']}; border-radius: 16px;
                 padding: 5px 10px; font-size: 13px; selection-background-color: {t['accent']}; selection-color: {on_accent}; }}
    QLineEdit:focus {{ border: 1px solid {t['accent']}; background: {mix(t['bg'], t['accent'], .05)}; }}
    QTabBar {{ background: transparent; }}
    QTabBar::tab {{ background: transparent; color: {t['muted']}; padding: 7px 10px; margin: 6px 1px 0 1px;
                    border-top-left-radius: 10px; border-top-right-radius: 10px; min-width: 100px; max-width: 220px; }}
    QTabBar::tab:selected {{ background: {vgrad(mix(t['surface'], t['accent'], .14), mix(t['surface'], t['accent'], .07))};
                             color: {t['text']}; }}
    QTabBar::tab:hover:!selected {{ background: {mix(t['bg'], t['surface'], .6)}; color: {t['text']}; }}
    QProgressBar {{ background: {t['surface']}; border: none; min-height: 2px; max-height: 2px; }}
    QProgressBar::chunk {{ background: {accents}; }}
    QMenu {{ background: {t['surface']}; color: {t['text']}; border: 1px solid {t['border']}; padding: 5px; }}
    QMenu::item {{ padding: 6px 24px 6px 10px; border-radius: 6px; }}
    QMenu::item:selected {{ background: {accents}; color: {on_accent}; }}
    QMenu::item:disabled {{ color: {t['muted']}; }}
    QMenu::separator {{ height: 1px; background: {t['border']}; margin: 4px 8px; }}
    QListView, QTreeView {{ background: {t['surface']}; color: {t['text']}; border: 1px solid {t['border']};
                            border-radius: 8px; outline: none; padding: 4px; }}
    QListView::item, QTreeView::item {{ padding: 4px; }}
    QListView::item:selected, QTreeView::item:selected {{ background: {accents}; color: {on_accent}; border-radius: 4px; }}
    QHeaderView::section {{ background: {t['surface']}; color: {t['muted']}; border: none; padding: 5px; }}
    QPushButton {{ background: {t['surface']}; color: {t['text']}; border: 1px solid {t['border']}; border-radius: 8px;
                   padding: 6px 14px; }}
    QPushButton:hover {{ border-color: {t['accent']};
                         background: {hgrad(mix(t['surface'], t['accent'], .15), mix(t['surface'], t['accent2'], .15))}; }}
    QLabel, QCheckBox {{ color: {t['text']}; }}
    QStatusBar {{ background: {t['bg']}; color: {t['muted']}; font-size: 11px; }}
    """


def newtab_html(t, bookmarks, snow):
    tiles = "".join(
        f'<a class="tile" href="{html.escape(b["url"])}">'
        f'<img src="https://icons.duckduckgo.com/ip3/{html.escape(QUrl(b["url"]).host())}.ico">'
        f'<span>{html.escape(b["title"])}</span></a>'
        for b in bookmarks[:12])
    snow_script = f"<script>{snow_js(snow_color(t), shadow=is_light(t))}</script>" if snow else ""
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>New Tab</title><style>
    html, body {{ height: 100%; margin: 0; color: {t['text']}; font-family: -apple-system, system-ui, sans-serif; }}
    body {{ display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 28px; overflow: hidden;
            background: radial-gradient(1100px 650px at 12% -10%, {mix(t['surface'], t['accent'], .28)}, transparent 70%),
                        radial-gradient(1000px 650px at 105% 110%, {mix(t['surface'], t['accent2'], .28)}, transparent 70%),
                        {t['surface']}; }}
    @keyframes rise {{ from {{ opacity: 0; transform: translateY(14px); }} }}
    @keyframes shine {{ to {{ background-position: 200% center; }} }}
    h1 {{ font-size: 50px; font-weight: 750; margin: 0; letter-spacing: -1.5px; color: transparent;
          background: linear-gradient(90deg, {t['accent']}, {t['accent2']}, {t['accent']}) 0 center / 200% auto;
          -webkit-background-clip: text; animation: rise .6s ease both, shine 6s linear infinite; }}
    form {{ width: min(600px, 86vw); animation: rise .6s .08s ease both; }}
    input {{ width: 100%; box-sizing: border-box; padding: 15px 24px; font-size: 16px; border-radius: 28px; outline: none;
             border: 1px solid {t['border']}; background: {t['bg']}cc; color: {t['text']};
             transition: box-shadow .25s, border-color .25s; }}
    input:focus {{ border-color: {t['accent']}; box-shadow: 0 0 0 4px {t['accent']}30, 0 10px 34px {t['accent2']}30; }}
    .tiles {{ display: grid; grid-template-columns: repeat(auto-fill, 104px); gap: 14px; width: min(600px, 86vw);
              justify-content: center; animation: rise .6s .16s ease both; }}
    .tile {{ display: flex; flex-direction: column; align-items: center; gap: 8px; padding: 14px 6px; border-radius: 16px;
             text-decoration: none; color: {t['muted']}; font-size: 12px; transition: transform .2s, box-shadow .2s, color .2s; }}
    .tile:hover {{ color: {t['text']}; transform: translateY(-4px); box-shadow: 0 10px 24px #0000002a;
                   background: linear-gradient(160deg, {mix(t['surface'], t['accent'], .2)}, {mix(t['surface'], t['accent2'], .2)}); }}
    .tile img {{ width: 32px; height: 32px; border-radius: 10px; background: {t['bg']}; padding: 6px; }}
    .tile span {{ max-width: 92px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
    </style></head><body>
    <h1>Simple Browser</h1>
    <form action="https://duckduckgo.com/"><input name="q" placeholder="Search DuckDuckGo" autofocus></form>
    <div class="tiles">{tiles}</div>
    {snow_script}
    </body></html>"""


# Snow for web pages: a click-through canvas on top of the page. %COLOR% is "r,g,b".
SNOW_JS = """(() => {
  if (window.top !== window || document.getElementById('__sb_snow')) return;
  const c = document.createElement('canvas');
  c.id = '__sb_snow';
  c.style.cssText = 'position:fixed;inset:0;width:100vw;height:100vh;pointer-events:none;z-index:2147483647';
  (document.body || document.documentElement).appendChild(c);
  const ctx = c.getContext('2d');
  let W = 0, H = 0, run = true;
  const size = () => {
    const d = devicePixelRatio || 1;
    W = innerWidth; H = innerHeight;
    c.width = W * d; c.height = H * d;
    ctx.setTransform(d, 0, 0, d, 0, 0);
  };
  size();
  addEventListener('resize', size);
  const mk = any => {
    const r = Math.random() * 2.6 + 0.8;
    return {x: Math.random() * W, y: any ? Math.random() * H : -6, r, vy: 0.3 + r * 0.28,
            d: Math.random() * 0.7 + 0.3, p: Math.random() * 6.28, a: Math.random() * 0.5 + 0.4};
  };
  const flakes = Array.from({length: Math.min(170, Math.round(W * H / 9000))}, () => mk(true));
  window.__sbSnowStop = () => { run = false; c.remove(); };
  const tick = t => {
    if (!run) return;
    ctx.clearRect(0, 0, W, H);
    ctx.shadowColor = 'rgba(0,30,70,%SHADOW%)';
    ctx.shadowBlur = 3;
    for (const f of flakes) {
      f.y += f.vy;
      f.x += Math.sin(t / 1000 * f.d + f.p) * 0.45;
      if (f.y > H + 6) Object.assign(f, mk(false));
      ctx.fillStyle = `rgba(%COLOR%,${f.a})`;
      ctx.beginPath();
      ctx.arc(f.x, f.y, f.r, 0, 6.2832);
      ctx.fill();
    }
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
})();"""
SNOW_STOP_JS = "window.__sbSnowStop && window.__sbSnowStop();"


def snow_js(color, shadow):
    c = QColor(color)
    return SNOW_JS.replace("%COLOR%", f"{c.red()},{c.green()},{c.blue()}").replace("%SHADOW%", "0.4" if shadow else "0")


def attach_child_window(child, parent):
    """macOS: makes `child` a child window of `parent`, so the window server moves them together.

    Without this the snow window only caught up with the browser on its next frame, so dragging
    the browser left a trail of snow over other apps. Uses the Objective-C runtime directly via
    ctypes: [[parent window] addChildWindow:[child window] ordered:NSWindowAbove].
    """
    if QApplication.platformName() != "cocoa":  # e.g. the offscreen platform: winId() isn't an NSView there
        return
    objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
    objc.sel_registerName.restype = ctypes.c_void_p
    objc.sel_registerName.argtypes = [ctypes.c_char_p]
    send_id = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(("objc_msgSend", objc))
    send_add = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_long)(
        ("objc_msgSend", objc))
    window = objc.sel_registerName(b"window")
    parent_ns = send_id(int(parent.winId()), window)  # winId() is the NSView; ask it for its NSWindow
    child_ns = send_id(int(child.winId()), window)
    if parent_ns and child_ns:
        send_add(parent_ns, objc.sel_registerName(b"addChildWindow:ordered:"), child_ns, 1)  # 1 = NSWindowAbove


class SnowOverlay(QWidget):
    """Snowflakes drifting down over the tabs and toolbars. Mouse clicks pass straight through it.

    It is its own see-through window floating over the browser rather than a child widget: as a child,
    every frame made Qt recomposite the whole window including the web page, which cost ~45% CPU.
    """

    def __init__(self, anchor, height_fn):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.NoDropShadowWindowHint)
        self.anchor, self.height_fn = anchor, height_fn
        for attr in (Qt.WidgetAttribute.WA_TranslucentBackground, Qt.WidgetAttribute.WA_ShowWithoutActivating,
                     Qt.WidgetAttribute.WA_TransparentForMouseEvents):
            self.setAttribute(attr)
        self.color = QColor("white")
        self.flakes = []
        self.t = 0.0
        self.enabled = False
        self.sprites = {}  # radius -> pre-drawn soft dot, so each frame is just pixmap blits
        self.timer = QTimer(self, interval=42, timeout=self.step)  # 24 fps is plenty for drifting snow
        QApplication.instance().applicationStateChanged.connect(lambda _state: self.sync())

    def set_running(self, on):
        self.enabled = on
        self.sync()

    def sync(self):
        """Only animate while the browser is the frontmost app and its window is on screen."""
        win = self.anchor.window()
        on = (self.enabled and win.isVisible() and not win.isMinimized()
              and QApplication.applicationState() == Qt.ApplicationState.ApplicationActive)
        if on and not self.timer.isActive():
            self.timer.start()
            self.show()
            self.step()  # put it in place first: the child window keeps its offset from here on
            attach_child_window(self, win)  # hiding detaches it, so this happens on every show
        elif not on and self.timer.isActive():
            self.timer.stop()
            self.hide()

    def new_flake(self, anywhere):
        r = random.uniform(0.8, 3.4)
        return dict(x=random.uniform(0, max(1, self.width())), y=random.uniform(-10, self.height()) if anywhere else -6,
                    r=r, vy=0.25 + r * 0.22, drift=random.uniform(0.3, 1.0), phase=random.uniform(0, 6.28),
                    a=random.uniform(0.35, 0.9), rot=random.uniform(0, 6.28), spin=random.uniform(-0.04, 0.04))

    def step(self):
        h = self.height_fn()
        geom = QRect(self.anchor.mapToGlobal(QPoint(0, 0)), QSize(self.anchor.width(), max(h, 1)))
        if geom != self.geometry():
            self.setGeometry(geom)
        if h <= 0:  # chrome hidden, e.g. fullscreen video
            return
        w = self.width()
        target = max(12, min(100, w * h // 1800))
        while len(self.flakes) < target:
            self.flakes.append(self.new_flake(True))
        del self.flakes[target:]
        self.t += 0.042
        for f in self.flakes:
            f["y"] += f["vy"] * 1.27  # same speed as before at the lower frame rate
            f["x"] += math.sin(self.t * f["drift"] + f["phase"]) * 0.45
            f["rot"] += f["spin"] * 1.27
            if f["y"] > h + 6 or not -6 < f["x"] < w + 6:
                f.update(self.new_flake(False))
        self.update()

    def set_color(self, color):
        self.color = QColor(color)
        self.sprites.clear()

    def sprite(self, r):
        key = round(r * 4)  # quarter-pixel radius buckets
        if key not in self.sprites:
            size = math.ceil(key / 4 * 2 + 2)
            pix = QPixmap(size * 2, size * 2)
            pix.setDevicePixelRatio(2)
            pix.fill(Qt.GlobalColor.transparent)
            p = QPainter(pix)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(self.color)
            p.drawEllipse(QPointF(size / 2, size / 2), key / 4, key / 4)
            p.end()
            self.sprites[key] = pix
        return self.sprites[key]

    def paintEvent(self, _):
        p = QPainter(self)
        h = self.height()
        crystals = []
        for f in self.flakes:
            alpha = f["a"] * max(0.0, min(1.0, (h - f["y"]) / 18))  # fade out at the bottom edge
            if f["r"] > 2.7:  # the big ones get little crystal arms
                crystals.append((f, alpha))
                continue
            pix = self.sprite(f["r"])
            half = pix.width() / 4
            p.setOpacity(alpha)
            p.drawPixmap(QPointF(f["x"] - half, f["y"] - half), pix)
        p.setOpacity(1)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for f, alpha in crystals:
            c = QColor(self.color)
            c.setAlphaF(alpha)
            p.setPen(QPen(c, 1.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            for k in range(3):
                a = f["rot"] + k * math.pi / 3
                dx, dy = math.cos(a) * f["r"] * 1.4, math.sin(a) * f["r"] * 1.4
                p.drawLine(QPointF(f["x"] - dx, f["y"] - dy), QPointF(f["x"] + dx, f["y"] + dy))
        p.end()


class AdBlocker(QWebEngineUrlRequestInterceptor):
    def __init__(self, enabled):
        super().__init__()
        self.enabled = enabled

    def interceptRequest(self, info):
        if self.enabled:
            host = info.requestUrl().host()
            while host:  # ads.g.doubleclick.net -> g.doubleclick.net -> doubleclick.net -> net
                if host in AD_DOMAINS:
                    info.block(True)
                    return
                host = host.partition(".")[2]


class QuietPage(QWebEnginePage):
    def javaScriptConsoleMessage(self, *_):
        pass  # don't spam the terminal with every site's console.log / warnings


class WebView(QWebEngineView):
    def __init__(self, browser):
        super().__init__()
        self.browser = browser
        self.loading = False
        self.pending = None  # URL of a restored tab that hasn't been opened yet
        self.setPage(QuietPage(browser.profile, self))
        self.freeze_timer = QTimer(self, singleShot=True, interval=FREEZE_AFTER_MS, timeout=self.rest)
        self.discard_timer = QTimer(self, singleShot=True, interval=DISCARD_AFTER_MS, timeout=self.rest)

    def url_or_pending(self):
        return QUrl(self.pending) if self.pending else self.url()

    def set_background(self, hidden):
        if hidden:
            self.freeze_timer.start()
            self.discard_timer.start()
            return
        self.freeze_timer.stop()
        self.discard_timer.stop()
        if self.page().lifecycleState() != QWebEnginePage.LifecycleState.Active:
            self.page().setLifecycleState(QWebEnginePage.LifecycleState.Active)  # discarded tabs reload here
        if self.pending:
            url, self.pending = self.pending, None
            self.browser.load(self, url)

    def rest(self):
        # Qt recommends Active while a tab plays audio, has devtools open, etc., so those keep running
        page, State = self.page(), QWebEnginePage.LifecycleState
        if self.pending or self.isVisible() or page.recommendedState() == State.Active:
            return
        if not self.discard_timer.isActive():  # the 30-minute timer is the one that fired
            page.setLifecycleState(State.Discarded)
        elif page.lifecycleState() == State.Active:
            page.setLifecycleState(State.Frozen)

    def createWindow(self, _type):
        # target=_blank links and window.open() open in a new tab
        return self.browser.new_tab(blank=True)


class Browser(QMainWindow):
    def __init__(self, profile, settings):
        super().__init__()
        self.profile, self.s = profile, settings
        self.closed = []      # recently closed tab URLs, for ⇧⌘T
        self.cookies = {}     # (domain, name, path) -> QNetworkCookie
        self.downloads = []
        self.completer_dirty = False
        self.save_timer = QTimer(self, singleShot=True, interval=1500, timeout=self.save_now)
        self.resize(1280, 840)

        self.adblock = AdBlocker(self.s["adblock"])
        profile.setUrlRequestInterceptor(self.adblock)
        profile.settings().setAttribute(QWebEngineSettings.WebAttribute.FullScreenSupportEnabled, True)
        profile.settings().setAttribute(QWebEngineSettings.WebAttribute.ForceDarkMode, self.s["force_dark"])
        profile.downloadRequested.connect(self.on_download)
        store = profile.cookieStore()
        store.cookieAdded.connect(lambda c: self.cookies.__setitem__(self.cookie_key(c), QNetworkCookie(c)))
        store.cookieRemoved.connect(lambda c: self.cookies.pop(self.cookie_key(c), None))
        store.setCookieFilter(lambda req: not (self.s["block_third_party_cookies"] and req.thirdParty))
        store.loadAllCookies()

        # --- tab row
        self.tabbar = QTabBar(movable=True, expanding=False, drawBase=False,
                              elideMode=Qt.TextElideMode.ElideRight, usesScrollButtons=True)
        self.tabbar.currentChanged.connect(self.on_tab_changed)
        self.tabbar.tabMoved.connect(self.on_tab_moved)
        self.plus_btn = plus = QToolButton(objectName="newtab", toolTip="New tab (⌘T)", clicked=lambda: self.new_tab())
        self.tabrow = QWidget(objectName="tabrow")
        row = QHBoxLayout(self.tabrow)
        row.setContentsMargins(8, 0, 8, 0)
        row.setSpacing(2)
        row.addWidget(self.tabbar)
        row.addWidget(plus)
        row.addStretch()

        # --- navigation bar
        self.nav = QToolBar(objectName="navbar", movable=False, iconSize=QSize(18, 18))
        self.back_act = self.nav.addAction("Back", lambda: self.view().back())
        self.fwd_act = self.nav.addAction("Forward", lambda: self.view().forward())
        self.reload_act = self.nav.addAction("Reload", self.reload_or_stop)
        self.home_act = self.nav.addAction("New tab page", lambda: self.load(self.view(), None))
        self.back_act.setShortcut(QKeySequence.StandardKey.Back)
        self.fwd_act.setShortcut(QKeySequence.StandardKey.Forward)
        self.reload_act.setShortcut(QKeySequence.StandardKey.Refresh)
        self.address = QLineEdit(placeholderText="Search or enter address")
        self.address.returnPressed.connect(lambda: self.navigate(self.address.text()))
        self.search_act = self.address.addAction(QIcon(), QLineEdit.ActionPosition.LeadingPosition)
        self.star_act = self.address.addAction(QIcon(), QLineEdit.ActionPosition.TrailingPosition)
        self.star_act.triggered.connect(self.toggle_bookmark)
        self.url_model = QStringListModel(self)
        self.completer = QCompleter(self.url_model, self, caseSensitivity=Qt.CaseSensitivity.CaseInsensitive,
                                    filterMode=Qt.MatchFlag.MatchContains, maxVisibleItems=8)
        self.completer.activated.connect(self.navigate)
        self.address.setCompleter(self.completer)
        self.nav.addWidget(self.address)
        self.menu_btn = QToolButton(toolTip="Menu", popupMode=QToolButton.ToolButtonPopupMode.InstantPopup,
                                    iconSize=QSize(18, 18))
        self.menu_btn.setMenu(self.build_menu())
        self.nav.addWidget(self.menu_btn)

        # --- bookmarks bar
        self.bookmarks_bar = QToolBar(objectName="bookmarks", movable=False)
        self.bookmarks_bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.bookmarks_bar.customContextMenuRequested.connect(self.bookmark_menu)

        self.progress = QProgressBar(textVisible=False, maximum=100, value=0)
        self.stack = QStackedWidget()

        # --- find bar
        self.findbar = QToolBar(objectName="findbar", movable=False, visible=False, iconSize=QSize(16, 16))
        self.find_edit = QLineEdit(placeholderText="Find in page", maximumWidth=280)
        self.find_edit.textChanged.connect(lambda: self.find())
        self.find_edit.returnPressed.connect(lambda: self.find())
        self.find_label = QLabel()
        self.findbar.addWidget(self.find_edit)
        self.find_up_act = self.findbar.addAction("Previous match", lambda: self.find(backward=True))
        self.find_down_act = self.findbar.addAction("Next match", lambda: self.find())
        self.findbar.addWidget(self.find_label)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.findbar.addWidget(spacer)
        self.find_close_act = self.findbar.addAction("Close", self.hide_find)
        QShortcut(QKeySequence("Escape"), self.find_edit, self.hide_find,
                  context=Qt.ShortcutContext.WidgetShortcut)

        central = QWidget()
        lay = QVBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        for w in (self.tabrow, self.nav, self.bookmarks_bar, self.progress, self.stack, self.findbar):
            lay.addWidget(w)
        self.setCentralWidget(central)
        self.snow = SnowOverlay(central, lambda: max(
            (w.geometry().bottom() + 1 for w in (self.tabrow, self.nav, self.bookmarks_bar) if w.isVisible()), default=0))
        self.snow.set_running(self.s["snow"])
        self.set_page_snow(self.s["snow_pages"])
        self.statusBar().setSizeGripEnabled(False)
        self.statusBar().messageChanged.connect(lambda m: self.statusBar().setVisible(bool(m)))
        self.statusBar().hide()

        self.apply_theme(self.s["theme"])
        self.rebuild_bookmarks()
        self.update_completer()

        urls = sys.argv[1:] or (self.s["session"] if self.s["restore_session"] else []) or [None]
        for n, u in enumerate(urls):
            self.new_tab(u, lazy=n > 0 and bool(u))
        self.tabbar.setCurrentIndex(0)

    # ---------- menu
    def build_menu(self):
        m = QMenu(self)

        def add(menu, text, fn, shortcut=None, checked=None):
            act = menu.addAction(text)
            act.triggered.connect(fn)
            if shortcut:
                act.setShortcut(QKeySequence(shortcut))
                self.addAction(act)  # so the shortcut works while the menu is closed
            if checked is not None:
                act.setCheckable(True)
                act.setChecked(checked)
            return act

        add(m, "New tab", lambda: self.new_tab(), "Ctrl+T")
        add(m, "Reopen closed tab", self.reopen_tab, "Ctrl+Shift+T")
        add(m, "Close tab", lambda: self.close_tab(self.tabbar.currentIndex()), "Ctrl+W")
        m.addSeparator()
        themes = m.addMenu("Theme")
        group = QActionGroup(self)
        for name, t in THEMES.items():
            act = add(themes, name, lambda _=False, n=name: self.apply_theme(n), checked=name == self.s["theme"])
            act.setIcon(swatch_icon(t))
            group.addAction(act)
        add(m, "Dark mode for websites", self.toggle_force_dark, checked=self.s["force_dark"])
        add(m, "Block ads && trackers", self.toggle_adblock, checked=self.s["adblock"])
        m.addSeparator()
        add(m, "Let it snow", self.toggle_snow, checked=self.s["snow"]).setIcon(vector_icon("snow", "#6cc4ff"))
        add(m, "Snow on websites too", self.toggle_page_snow, checked=self.s["snow_pages"])
        m.addSeparator()
        add(m, "Reopen tabs on launch", lambda on: self.s.update(restore_session=on), checked=self.s["restore_session"])
        m.addSeparator()
        add(m, "Bookmark this page", self.toggle_bookmark, "Ctrl+D")
        add(m, "History…", self.show_history, "Ctrl+Y")
        add(m, "Cookies && site data…", self.show_cookies)
        add(m, "Open Downloads folder", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path.home() / "Downloads"))))
        m.addSeparator()
        add(m, "Find in page…", self.show_find, "Ctrl+F")
        add(m, "Zoom in", lambda: self.zoom(0.1), "Ctrl+=")
        add(m, "Zoom out", lambda: self.zoom(-0.1), "Ctrl+-")
        add(m, "Actual size", lambda: self.zoom(0), "Ctrl+0")
        m.addSeparator()
        add(m, "Clear browsing data…", self.clear_data)

        for seq, fn in [("Ctrl+L", lambda: (self.address.setFocus(), self.address.selectAll())),
                        ("Ctrl+Shift+]", lambda: self.cycle_tab(1)), ("Ctrl+Shift+[", lambda: self.cycle_tab(-1)),
                        ("Meta+Tab", lambda: self.cycle_tab(1)), ("Meta+Shift+Tab", lambda: self.cycle_tab(-1))]:
            QShortcut(QKeySequence(seq), self, fn)
        return m

    # ---------- tabs
    def view(self):
        return self.stack.currentWidget()

    def views(self):
        return [self.stack.widget(i) for i in range(self.stack.count())]

    def new_tab(self, url=None, blank=False, lazy=False):
        view = WebView(self)
        page = view.page()
        self.stack.addWidget(view)
        i = self.tabbar.addTab("New Tab")
        t = THEMES[self.s["theme"]]
        close = QToolButton(objectName="tabclose", toolTip="Close tab (⌘W)", iconSize=QSize(12, 12),
                            icon=vector_icon("close", t["muted"]))
        close.clicked.connect(lambda _=False, v=view: self.close_tab(self.stack.indexOf(v)))
        self.tabbar.setTabButton(i, QTabBar.ButtonPosition.RightSide, close)
        view.titleChanged.connect(lambda t, v=view: self.on_title(v, t))
        view.iconChanged.connect(lambda icon, v=view: self.tabbar.setTabIcon(self.stack.indexOf(v), icon))
        view.urlChanged.connect(lambda _u, v=view: self.refresh(v))
        view.loadStarted.connect(lambda v=view: self.on_load_started(v))
        view.loadProgress.connect(lambda p, v=view: v is self.view() and self.progress.setValue(p))
        view.loadFinished.connect(lambda ok, v=view: self.on_loaded(v, ok))
        page.linkHovered.connect(lambda u: self.statusBar().showMessage(u))
        page.fullScreenRequested.connect(self.on_fullscreen)
        page.findTextFinished.connect(self.on_find_result)
        if lazy:  # restored tab: just remember the URL until it's selected
            view.pending = url
            self.tabbar.setTabText(i, QUrl(url).host() or url)
            self.tabbar.setTabToolTip(i, url)
            view.set_background(True)
            return view
        if not blank:
            self.load(view, url)
        self.tabbar.setCurrentIndex(i)
        return view

    def load(self, view, url):
        if not url or (isinstance(url, QUrl) and is_newtab(url)):
            view.setHtml(newtab_html(THEMES[self.s["theme"]], self.s["bookmarks"], self.s["snow"]), NEWTAB)
            if view is self.view():
                self.address.setFocus()
        else:
            view.setUrl(url if isinstance(url, QUrl) else to_url(url))

    def navigate(self, text):
        if text.strip():
            self.view().setUrl(to_url(text))
            self.view().setFocus()

    def close_tab(self, i):
        view = self.stack.widget(i)
        if not is_newtab(view.url_or_pending()):
            self.closed.append(view.url_or_pending())
        if self.tabbar.count() == 1:
            self.close()
            return
        self.stack.removeWidget(view)  # before removeTab so indices stay in sync
        self.tabbar.removeTab(i)
        view.deleteLater()

    def reopen_tab(self):
        if self.closed:
            self.new_tab(self.closed.pop())

    def cycle_tab(self, step):
        self.tabbar.setCurrentIndex((self.tabbar.currentIndex() + step) % self.tabbar.count())

    def on_tab_changed(self, i):
        if i >= 0:
            old = self.view()
            self.stack.setCurrentIndex(i)
            view = self.view()
            if old is not None and old is not view:
                old.set_background(True)
            view.set_background(False)
            self.progress.setValue(0 if not view.loading else self.progress.value())
            self.refresh()
            if self.findbar.isVisible():
                self.find()

    def on_tab_moved(self, src, dst):
        w = self.stack.widget(src)
        self.stack.removeWidget(w)
        self.stack.insertWidget(dst, w)

    def on_title(self, view, title):
        i = self.stack.indexOf(view)
        self.tabbar.setTabText(i, title or "Untitled")
        self.tabbar.setTabToolTip(i, title)
        h = self.s["history"]
        if h and h[-1]["url"] == view.url().toString():
            h[-1]["title"] = title
        self.refresh(view)

    def on_load_started(self, view):
        view.loading = True
        self.refresh(view)

    def on_loaded(self, view, ok):
        view.loading = False
        if view is self.view():
            self.progress.setValue(0)
        url = view.url()
        if ok and url.scheme() in ("http", "https"):
            h = self.s["history"]
            if not h or h[-1]["url"] != url.toString():
                h.append({"url": url.toString(), "title": view.title(), "time": int(time.time())})
                del h[:-3000]
                self.completer_dirty = True
                self.save()
        self.refresh(view)

    def refresh(self, v=None):
        view = self.view()
        if view is None or (v is not None and v is not view):
            return
        url = view.url()
        if not self.address.hasFocus():
            self.address.setText("" if is_newtab(url) else url.toString())
            self.address.setCursorPosition(0)
        self.back_act.setEnabled(view.history().canGoBack())
        self.fwd_act.setEnabled(view.history().canGoForward())
        t = THEMES[self.s["theme"]]
        self.reload_act.setIcon(vector_icon("close" if view.loading else "reload", t["text"]))
        self.reload_act.setToolTip("Stop" if view.loading else "Reload (⌘R)")
        starred = any(b["url"] == url.toString() for b in self.s["bookmarks"])
        self.star_act.setIcon(vector_icon("star", t["accent"] if starred else t["muted"], filled=starred))
        self.star_act.setToolTip("Remove bookmark" if starred else "Bookmark this page (⌘D)")
        self.setWindowTitle(f"{view.title() or 'New Tab'} — Simple Browser")

    def reload_or_stop(self):
        self.view().stop() if self.view().loading else self.view().reload()

    def zoom(self, delta):
        v = self.view()
        v.setZoomFactor(1.0 if delta == 0 else max(0.25, min(5.0, v.zoomFactor() + delta)))
        self.statusBar().showMessage(f"Zoom {round(v.zoomFactor() * 100)}%", 1500)

    # ---------- look & settings
    def apply_theme(self, name):
        self.s["theme"] = name
        t = THEMES[name]
        QApplication.instance().setStyleSheet(stylesheet(t))
        for act, icon in ((self.back_act, "back"), (self.fwd_act, "forward"), (self.home_act, "home"),
                          (self.find_up_act, "up"), (self.find_down_act, "down"), (self.find_close_act, "close")):
            act.setIcon(vector_icon(icon, t["text"], t["muted"]))
        self.plus_btn.setIcon(vector_icon("plus", t["text"]))
        self.menu_btn.setIcon(vector_icon("menu", t["text"]))
        self.search_act.setIcon(vector_icon("search", t["muted"]))
        for i in range(self.tabbar.count()):
            self.tabbar.tabButton(i, QTabBar.ButtonPosition.RightSide).setIcon(vector_icon("close", t["muted"]))
        if hasattr(self, "snow"):
            self.snow.set_color(snow_color(t))
        for v in self.views():
            if is_newtab(v.url()):
                self.load(v, None)
        self.refresh()
        self.save()

    def toggle_force_dark(self, on):
        self.s["force_dark"] = on
        self.profile.settings().setAttribute(QWebEngineSettings.WebAttribute.ForceDarkMode, on)
        for v in self.views():
            if not is_newtab(v.url()):
                v.reload()
        self.save()

    def toggle_snow(self, on):
        self.s["snow"] = on
        self.snow.set_running(on)
        for v in self.views():
            if is_newtab(v.url()):
                self.load(v, None)
        self.save()

    def toggle_page_snow(self, on):
        self.s["snow_pages"] = on
        self.set_page_snow(on)
        self.save()

    def set_page_snow(self, on):
        """Adds/removes the snow script that the profile injects into every page."""
        world = QWebEngineScript.ScriptWorldId.ApplicationWorld.value
        scripts = self.profile.scripts()
        for old in scripts.find("snow"):
            scripts.remove(old)
        if on:
            script = QWebEngineScript()
            script.setName("snow")
            script.setSourceCode(snow_js("#ffffff", shadow=True))
            script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentReady)
            script.setWorldId(world)
            script.setRunsOnSubFrames(False)
            scripts.insert(script)
        for v in self.views():
            if not is_newtab(v.url()):
                v.page().runJavaScript(snow_js("#ffffff", shadow=True) if on else SNOW_STOP_JS, world)

    def toggle_adblock(self, on):
        self.s["adblock"] = self.adblock.enabled = on
        self.save()

    def save(self):
        """Coalesces the many small changes (each page load, theme switch…) into one write."""
        self.save_timer.start()

    def save_now(self):
        self.save_timer.stop()
        if self.completer_dirty:
            self.update_completer()
        self.s["session"] = [v.url_or_pending().toString() for v in self.views() if not is_newtab(v.url_or_pending())]
        DATA.mkdir(parents=True, exist_ok=True)
        tmp = SETTINGS.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.s, separators=(",", ":")))
        tmp.replace(SETTINGS)  # atomic: a crash mid-write can't corrupt settings

    def update_completer(self):
        self.completer_dirty = False
        seen = dict.fromkeys([b["url"] for b in self.s["bookmarks"]] + [h["url"] for h in reversed(self.s["history"])])
        self.url_model.setStringList(list(seen))

    # ---------- bookmarks
    def toggle_bookmark(self):
        view = self.view()
        if is_newtab(view.url()):
            return
        url = view.url().toString()
        bm = self.s["bookmarks"]
        if any(b["url"] == url for b in bm):
            self.s["bookmarks"] = [b for b in bm if b["url"] != url]
        else:
            bm.append({"title": view.title() or url, "url": url})
        self.rebuild_bookmarks()
        self.update_completer()
        self.refresh()
        self.save()

    def rebuild_bookmarks(self):
        bar = self.bookmarks_bar
        bar.clear()
        for b in self.s["bookmarks"]:
            title = b["title"] if len(b["title"]) <= 24 else b["title"][:23] + "…"
            act = bar.addAction(title, lambda u=b["url"]: self.navigate(u))
            act.setToolTip(b["url"])
            act.setData(b["url"])
        if not self.s["bookmarks"]:
            bar.addAction("Press ⌘D to bookmark a page").setEnabled(False)

    def bookmark_menu(self, pos):
        act = self.bookmarks_bar.actionAt(pos)
        if not act or not act.data():
            return
        menu = QMenu(self)
        open_new = menu.addAction("Open in new tab")
        remove = menu.addAction("Remove bookmark")
        chosen = menu.exec(self.bookmarks_bar.mapToGlobal(pos))
        if chosen is open_new:
            self.new_tab(act.data())
        elif chosen is remove:
            self.s["bookmarks"] = [b for b in self.s["bookmarks"] if b["url"] != act.data()]
            self.rebuild_bookmarks()
            self.refresh()
            self.save()

    # ---------- find in page
    def show_find(self):
        self.findbar.show()
        self.find_edit.setFocus()
        self.find_edit.selectAll()
        self.find()

    def hide_find(self):
        self.findbar.hide()
        self.find_label.clear()
        self.view().findText("")
        self.view().setFocus()

    def find(self, backward=False):
        text = self.find_edit.text()
        if backward:
            self.view().findText(text, QWebEnginePage.FindFlag.FindBackward)
        else:
            self.view().findText(text)
        if not text:
            self.find_label.clear()

    def on_find_result(self, r):
        if self.find_edit.text():
            n = r.numberOfMatches()
            self.find_label.setText(f"  {r.activeMatch()} of {n}  " if n else "  No matches  ")

    # ---------- fullscreen video
    def on_fullscreen(self, req):
        req.accept()
        on = req.toggleOn()
        for w in (self.tabrow, self.nav, self.bookmarks_bar, self.progress):
            w.setVisible(not on)
        self.showFullScreen() if on else self.showNormal()

    # ---------- downloads
    def on_download(self, req):
        default = str(Path.home() / "Downloads" / req.downloadFileName())
        path, _ = QFileDialog.getSaveFileName(self, "Save file", default)
        if not path:
            req.cancel()
            return
        req.setDownloadDirectory(str(Path(path).parent))
        req.setDownloadFileName(Path(path).name)
        name = Path(path).name

        def progress():
            total = req.totalBytes()
            pct = f" {100 * req.receivedBytes() // total}%" if total > 0 else ""
            self.statusBar().showMessage(f"⬇ Downloading {name}{pct}")

        def finished():
            ok = req.state() == req.DownloadState.DownloadCompleted
            self.statusBar().showMessage(f"✓ Downloaded {name}" if ok else f"✕ Download failed: {name}", 6000)

        req.receivedBytesChanged.connect(progress)
        req.isFinishedChanged.connect(finished)
        req.accept()
        self.downloads.append(req)

    # ---------- history
    def show_history(self):
        dlg = QDialog(self, windowTitle="History")
        dlg.resize(720, 520)
        lay = QVBoxLayout(dlg)
        search = QLineEdit(placeholderText="Search history")
        lst = QListWidget()

        def fill():
            lst.clear()
            q = search.text().lower()
            shown = 0
            for h in reversed(self.s["history"]):
                if q in h["url"].lower() or q in (h["title"] or "").lower():
                    when = time.strftime("%b %d  %H:%M", time.localtime(h["time"]))
                    item = QListWidgetItem(f"{when}    {h['title'] or h['url']}")
                    item.setToolTip(h["url"])
                    item.setData(ROLE, h["url"])
                    lst.addItem(item)
                    shown += 1
                    if shown >= 500:
                        break

        def clear():
            self.s["history"].clear()
            self.update_completer()
            self.save()
            fill()

        search.textChanged.connect(fill)
        lst.itemActivated.connect(lambda item: (self.new_tab(item.data(ROLE)), dlg.accept()))
        btn = QPushButton("Clear all history", clicked=clear)
        for w in (search, lst, btn):
            lay.addWidget(w)
        fill()
        dlg.exec()

    # ---------- cookies
    @staticmethod
    def cookie_key(c):
        return c.domain(), bytes(c.name()), c.path()

    def show_cookies(self):
        store = self.profile.cookieStore()
        dlg = QDialog(self, windowTitle="Cookies & site data")
        dlg.resize(760, 540)
        lay = QVBoxLayout(dlg)
        summary = QLabel()
        filt = QLineEdit(placeholderText="Filter by site")
        tree = QTreeWidget(columnCount=3, selectionMode=QTreeWidget.SelectionMode.ExtendedSelection)
        tree.setHeaderLabels(["Site / cookie", "Value", "Expires"])
        tree.setColumnWidth(0, 300)
        tree.setColumnWidth(1, 260)

        def fill():
            tree.clear()
            q = filt.text().lower()
            sites = {}
            for c in self.cookies.values():
                d = c.domain().lstrip(".")
                if q in d:
                    sites.setdefault(d, []).append(c)
            for d in sorted(sites):
                top = QTreeWidgetItem([d, f"{len(sites[d])} cookie{'s' * (len(sites[d]) != 1)}", ""])
                top.setData(0, ROLE, d)
                for c in sites[d]:
                    exp = "When browser closes" if c.isSessionCookie() else c.expirationDate().toString("yyyy-MM-dd")
                    child = QTreeWidgetItem([bytes(c.name()).decode(errors="replace"),
                                             bytes(c.value()).decode(errors="replace")[:60], exp])
                    child.setData(0, ROLE, self.cookie_key(c))
                    top.addChild(child)
                tree.addTopLevelItem(top)
            n_sites = len({c.domain().lstrip(".") for c in self.cookies.values()})
            summary.setText(f"{len(self.cookies)} cookies from {n_sites} sites — saved in {DATA / 'profile'}")

        def delete(keys):
            for k in keys:
                c = self.cookies.pop(k, None)
                if c is not None:
                    store.deleteCookie(c)
            fill()

        def delete_selected():
            keys = set()
            for item in tree.selectedItems():
                data = item.data(0, ROLE)
                if isinstance(data, str):
                    keys |= {k for k, c in self.cookies.items() if c.domain().lstrip(".") == data}
                else:
                    keys.add(data)
            delete(keys)

        def delete_all():
            store.deleteAllCookies()
            self.cookies.clear()
            fill()

        third = QCheckBox("Block third-party cookies", checked=self.s["block_third_party_cookies"])
        third.toggled.connect(lambda on: (self.s.update(block_third_party_cookies=on), self.save()))
        filt.textChanged.connect(fill)
        buttons = QHBoxLayout()
        buttons.addWidget(third)
        buttons.addStretch()
        buttons.addWidget(QPushButton("Delete selected", clicked=delete_selected))
        buttons.addWidget(QPushButton("Delete all cookies", clicked=delete_all))
        for w in (summary, filt, tree):
            lay.addWidget(w)
        lay.addLayout(buttons)
        fill()
        dlg.exec()

    def clear_data(self):
        answer = QMessageBox.question(self, "Clear browsing data",
                                      "Delete all history, cookies and cached files?\nYou'll be signed out of websites.")
        if answer == QMessageBox.StandardButton.Yes:
            self.s["history"].clear()
            self.profile.cookieStore().deleteAllCookies()
            self.cookies.clear()
            self.profile.clearHttpCache()
            self.profile.clearAllVisitedLinks()
            self.update_completer()
            self.save()
            self.statusBar().showMessage("Browsing data cleared", 3000)

    # ---------- shutdown
    def closeEvent(self, event):
        self.save_now()
        self.snow.set_running(False)
        self.snow.close()
        super().closeEvent(event)

    def changeEvent(self, event):
        if event.type() == QEvent.Type.WindowStateChange and hasattr(self, "snow"):
            self.snow.sync()  # stop snowing while minimized
        super().changeEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        self.snow.sync()

    def shutdown(self):
        # pages must be destroyed before the profile, or Qt warns and may not flush cookies
        for v in self.views():
            sip.delete(v)


def log_error(*exc):
    # PyQt aborts the whole app on an uncaught error in a Qt callback; log it and keep browsing instead
    traceback.print_exception(*exc)


def main():
    sys.excepthook = log_error
    app = QApplication(sys.argv)
    app.setApplicationName("Simple Browser")
    app.setStyle("Fusion")  # the native macOS style ignores most theme colors on tabs
    DATA.mkdir(parents=True, exist_ok=True)
    if OLD_DATA.is_dir() and not SETTINGS.exists():
        for child in OLD_DATA.iterdir():
            if not (DATA / child.name).exists():
                shutil.move(child, DATA / child.name)
    profile = QWebEngineProfile("default", app)  # a named profile keeps cookies, logins, cache on disk
    profile.setPersistentStoragePath(str(DATA / "profile"))
    profile.setCachePath(str(DATA / "cache"))
    profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies)
    # some sites (e.g. Google sign-in) refuse browsers that advertise QtWebEngine
    profile.setHttpUserAgent(re.sub(r"QtWebEngine/\S+ ", "", profile.httpUserAgent()))
    win = Browser(profile, load_settings())
    win.show()
    code = app.exec()
    win.shutdown()
    sip.delete(profile)
    sys.exit(code)


if __name__ == "__main__":
    main()
