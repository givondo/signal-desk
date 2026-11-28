"""Installable desktop app (PWA) assets for Northcharts, standard library only.

Serves the web app manifest, a small service worker and the app icons, so
Chrome and Edge offer "Install Northcharts" and it opens in its own window
from the Start menu, dock or taskbar. Icons are drawn here as PNGs (no image
files to ship or deploy).
"""

from __future__ import annotations

import functools
import json
import struct
import zlib

BG = (11, 13, 16)
GOLD = (228, 192, 74)

PUBLIC_PATHS = ("/manifest.webmanifest", "/sw.js", "/icons/icon-192.png", "/icons/icon-512.png",
                "/icons/maskable-512.png", "/icons/apple-touch-icon.png", "/icons/mark.svg", "/favicon.ico")


def manifest() -> bytes:
    return json.dumps({
        "name": "Northcharts",
        "short_name": "Northcharts",
        "description": "Charts, signals and an agent desk for gold, FX, crypto, indices and oil.",
        "id": "/",
        "start_url": "/?source=desktop",
        "scope": "/",
        "display": "standalone",
        "display_override": ["window-controls-overlay", "standalone"],
        "background_color": "#0b0d10",
        "theme_color": "#0b0d10",
        "icons": [
            {"src": "/icons/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": "/icons/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": "/icons/maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
        "shortcuts": [
            {"name": "Agent desk", "url": "/?source=desktop#agents"},
            {"name": "Journal", "url": "/journal"},
            {"name": "Screener", "url": "/screener"},
            {"name": "Playbook", "url": "/playbook"},
        ],
    }).encode()


SERVICE_WORKER = b"""// Northcharts service worker: network first, so prices are never served stale.
// If the network is down, the last copy of the app shell is shown instead.
const SHELL = 'northchart-shell-v1';
self.addEventListener('install', e => { self.skipWaiting(); });
self.addEventListener('activate', e => { e.waitUntil(self.clients.claim()); });
self.addEventListener('fetch', e => {
  const r = e.request;
  if (r.method !== 'GET' || r.mode !== 'navigate') return;   // APIs and streams go straight to the network
  e.respondWith(fetch(r).then(res => {
    if (res.ok) { const copy = res.clone(); caches.open(SHELL).then(c => c.put('/', copy)); }
    return res;
  }).catch(() => caches.match('/')));
});
"""


def _png(w, h, rows):
    raw = b"".join(b"\x00" + bytes(r) for r in rows)

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


# The Northcharts mark: an N drawn as one price line (up, down, then a higher
# high) whose last leg breaks out north. Geometry on a 64-unit grid, shared by
# the SVG, the PNG app icons and the Windows .ico so they always match.
MARK_LINES = (((12.5, 52.5), (12.5, 26.5), (42.5, 48.5), (42.5, 13.5)),
              ((33.5, 20.5), (42.5, 11.5), (51.5, 20.5)))
MARK_STROKE = 7.0
GOLD_LO, GOLD_HI = (201, 162, 39), (243, 215, 116)


def mark_svg(color: str = "", tile: bool = False) -> str:
    """The mark as inline SVG. With no colour it uses the gold gradient."""
    paths = "".join('<path d="M' + " L".join(f"{x:g} {y:g}" for x, y in line) + '"/>' for line in MARK_LINES)
    if color:
        stroke, defs = color, ""
    else:
        stroke = "url(#ncg)"
        defs = ('<defs><linearGradient id="ncg" x1="0" y1="1" x2="1" y2="0">'
                '<stop offset="0" stop-color="#c9a227"/><stop offset="1" stop-color="#f3d774"/></linearGradient></defs>')
    bg = '<rect width="64" height="64" rx="14" fill="#0b0d10"/>' if tile else ""
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" aria-hidden="true">' + defs + bg
            + f'<g fill="none" stroke="{stroke}" stroke-width="{MARK_STROKE:g}" stroke-linecap="round" '
            'stroke-linejoin="round">' + paths + "</g></svg>")


def _seg_d2(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    qx, qy = ax + t * dx - px, ay + t * dy - py
    return qx * qx + qy * qy


@functools.lru_cache(maxsize=16)
def icon_rgba(size: int, maskable: bool = False):
    """RGBA rows: dark tile with the gold mark. Maskable icons fill the square
    and keep the mark inside the safe zone; 'any' icons have rounded corners."""
    s = float(size)
    radius = 0 if maskable else s * 0.22
    scale = (0.62 if maskable else 0.76) * s / 64.0      # grid units to pixels
    off = (s - 64 * scale) / 2
    segs = [(a[0], a[1], b[0], b[1]) for line in MARK_LINES for a, b in zip(line, line[1:])]
    r2 = (MARK_STROKE / 2) ** 2
    n = 4
    sub = [((k + 0.5) / n, (m + 0.5) / n) for k in range(n) for m in range(n)]

    def inside_tile(x, y):
        if radius == 0:
            return True
        cx = min(max(x, radius), s - radius)
        cy = min(max(y, radius), s - radius)
        return (x - cx) ** 2 + (y - cy) ** 2 <= radius ** 2

    r = MARK_STROKE / 2
    edge = 0.75 / scale                                   # 0.75 px in grid units
    inner2, outer2 = max(0.0, r - edge) ** 2, (r + edge) ** 2
    rows = []
    for j in range(size):
        row = []
        for i in range(size):
            tile = gold = 0
            cx, cy = (i + .5 - off) / scale, (j + .5 - off) / scale
            dc = min(_seg_d2(cx, cy, *sg) for sg in segs)  # one distance test per pixel ...
            near_corner = radius and (min(i, size - 1 - i) < radius + 1 and min(j, size - 1 - j) < radius + 1)
            if not near_corner and (dc >= outer2 or dc <= inner2):
                tile = len(sub)
                gold = len(sub) if dc <= inner2 else 0
            else:                                          # ... and sub-samples only on the edges
                for ox, oy in sub:
                    x, y = i + ox, j + oy
                    if inside_tile(x, y):
                        tile += 1
                        gx, gy = (x - off) / scale, (y - off) / scale
                        if any(_seg_d2(gx, gy, *sg) <= r2 for sg in segs):
                            gold += 1
            if tile:
                g = gold / tile
                gx, gy = (i + .5 - off) / scale, (j + .5 - off) / scale
                t = max(0.0, min(1.0, (gx + (64 - gy)) / 128))      # gradient bottom-left to top-right
                gc = [GOLD_LO[k] + (GOLD_HI[k] - GOLD_LO[k]) * t for k in range(3)]
                c = [round(BG[k] * (1 - g) + gc[k] * g) for k in range(3)]
                row.extend((c[0], c[1], c[2], tile * 255 // len(sub)))
            else:
                row.extend((0, 0, 0, 0))
        rows.append(row)
    return tuple(tuple(r) for r in rows)


@functools.lru_cache(maxsize=8)
def icon(size: int, maskable: bool = False) -> bytes:
    """PNG bytes, cached on disk so the drawing happens once per computer."""
    import hashlib
    import os
    tag = hashlib.md5(repr((MARK_LINES, MARK_STROKE, BG, GOLD_LO, GOLD_HI, size, maskable)).encode()).hexdigest()[:10]
    folder = os.path.join(os.environ.get("DATA_DIR") or os.path.dirname(os.path.abspath(__file__)), "icon-cache")
    path = os.path.join(folder, f"icon-{size}{'-m' if maskable else ''}-{tag}.png")
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        pass
    png = _png(size, size, icon_rgba(size, maskable))
    try:
        os.makedirs(folder, exist_ok=True)
        with open(path + ".tmp", "wb") as f:
            f.write(png)
        os.replace(path + ".tmp", path)
    except OSError:
        pass
    return png


def warm():
    """Draw every icon once in the background so the first request is instant."""
    import threading

    def run():
        for size, m in ((192, False), (512, False), (512, True), (180, True)):
            icon(size, m)
        ico()
    threading.Thread(target=run, daemon=True).start()


@functools.lru_cache(maxsize=1)
def ico() -> bytes:
    """Windows icon with PNG frames at 16, 24, 32, 48, 64 and 256 px."""
    sizes = (16, 24, 32, 48, 64, 256)
    frames = [icon(n) for n in sizes]
    head = struct.pack("<HHH", 0, 1, len(sizes))
    off = 6 + 16 * len(sizes)
    dirs = b""
    for n, f in zip(sizes, frames):
        dirs += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(f), off)
        off += len(f)
    return head + dirs + b"".join(frames)


def serve(path: str):
    """Return (content_type, body) for a PWA path, or None."""
    if path == "/manifest.webmanifest":
        return "application/manifest+json", manifest()
    if path == "/sw.js":
        return "text/javascript; charset=utf-8", SERVICE_WORKER
    if path == "/icons/icon-192.png":
        return "image/png", icon(192)
    if path == "/icons/icon-512.png":
        return "image/png", icon(512)
    if path == "/icons/maskable-512.png":
        return "image/png", icon(512, True)
    if path == "/icons/apple-touch-icon.png":
        return "image/png", icon(180, True)
    if path == "/icons/mark.svg":
        return "image/svg+xml", mark_svg(tile=True).encode()
    if path == "/favicon.ico":
        return "image/x-icon", ico()
    return None
