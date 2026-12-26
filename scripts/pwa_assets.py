"""Generate PWA manifest, app icons, and Service Worker for standalone mobile installation."""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw


def _render_icon_png(size: int, path: Path, *, maskable: bool = False) -> None:
    """Render a crisp geometric Chess Coach app icon (emerald + slate + stylized chess board & crown)."""
    img = Image.new("RGBA", (size, size), (11, 17, 32, 255))
    draw = ImageDraw.Draw(img)

    # Background rounded card (or full bleed for maskable)
    pad = int(size * (0.0 if maskable else 0.04))
    radius = int(size * (0.0 if maskable else 0.22))
    draw.rounded_rectangle(
        [pad, pad, size - pad, size - pad],
        radius=radius,
        fill=(15, 23, 42, 255),
    )

    # Subtle emerald top glow band
    glow_pad = int(size * (0.14 if maskable else 0.11))
    board_size = size - 2 * glow_pad
    cell = board_size / 4.0

    # Mini 4x4 translucent chessboard motif in center
    board_radius = int(size * 0.10)
    bx0, by0 = glow_pad, glow_pad
    bx1, by1 = size - glow_pad, size - glow_pad
    draw.rounded_rectangle([bx0 - 4, by0 - 4, bx1 + 4, by1 + 4], radius=board_radius, fill=(30, 41, 59, 255))

    for r in range(4):
        for c in range(4):
            x0 = int(bx0 + c * cell)
            y0 = int(by0 + r * cell)
            x1 = int(bx0 + (c + 1) * cell)
            y1 = int(by0 + (r + 1) * cell)
            col = (235, 236, 208, 255) if (r + c) % 2 == 0 else (119, 149, 86, 255)
            draw.rectangle([x0, y0, x1, y1], fill=col)

    # Bold centered dark-slate circle badge with emerald ring & white king crown silhouette
    cx, cy = size // 2, size // 2
    ring_r = int(size * 0.27)
    draw.ellipse([cx - ring_r - 5, cy - ring_r - 5, cx + ring_r + 5, cy + ring_r + 5], fill=(16, 185, 129, 255))
    draw.ellipse([cx - ring_r, cy - ring_r, cx + ring_r, cy + ring_r], fill=(15, 23, 42, 245))

    # Crisp stylized King crown + cross inside the badge
    s = ring_r * 0.65
    # Cross at top
    cw = max(2, int(s * 0.16))
    draw.rectangle([cx - cw, int(cy - s * 1.02), cx + cw, int(cy - s * 0.42)], fill=(248, 250, 252, 255))
    draw.rectangle([int(cx - s * 0.30), int(cy - s * 0.85), int(cx + s * 0.30), int(cy - s * 0.65)], fill=(248, 250, 252, 255))
    # Crown body polygon
    crown_pts = [
        (int(cx - s * 0.68), int(cy + s * 0.50)),
        (int(cx - s * 0.82), int(cy - s * 0.26)),
        (int(cx - s * 0.32), int(cy + s * 0.06)),
        (cx, int(cy - s * 0.42)),
        (int(cx + s * 0.32), int(cy + s * 0.06)),
        (int(cx + s * 0.82), int(cy - s * 0.26)),
        (int(cx + s * 0.68), int(cy + s * 0.50)),
    ]
    draw.polygon(crown_pts, fill=(248, 250, 252, 255))
    # Emerald base bar
    draw.rounded_rectangle(
        [int(cx - s * 0.72), int(cy + s * 0.58), int(cx + s * 0.72), int(cy + s * 0.82)],
        radius=max(2, int(s * 0.12)),
        fill=(16, 185, 129, 255),
    )

    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, format="PNG", optimize=True)


def generate_pwa_assets(out_dir: Path, username: str, cache_version: str = "v3") -> list[Path]:
    """Write PWA icons, manifest.json, and sw.js next to index.html."""
    out_dir.mkdir(parents=True, exist_ok=True)
    icons_dir = out_dir / "icons"
    icons_dir.mkdir(parents=True, exist_ok=True)

    icon_192 = icons_dir / "icon-192.png"
    icon_512 = icons_dir / "icon-512.png"
    icon_mask = icons_dir / "icon-maskable-512.png"

    _render_icon_png(192, icon_192, maskable=False)
    _render_icon_png(512, icon_512, maskable=False)
    _render_icon_png(512, icon_mask, maskable=True)

    manifest = {
        "name": f"Chess Coach — {username}",
        "short_name": "Chess Coach",
        "description": "Analisi longitudinale Chess.com, Revisione Partita con Stockfish, Puzzle Personali e Esploratore Aperture.",
        "start_url": "./index.html",
        "scope": "./",
        "display": "standalone",
        "orientation": "portrait-primary",
        "background_color": "#0b1120",
        "theme_color": "#0b1120",
        "lang": "it",
        "icons": [
            {"src": "icons/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": "icons/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": "icons/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
    }
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    sw_code = f"""// Chess Coach PWA Service Worker ({cache_version})
const CACHE_NAME = "chess-coach-{cache_version}";
const CORE_ASSETS = [
  "./",
  "./index.html",
  "./manifest.json",
  "./icons/icon-192.png",
  "./icons/icon-512.png",
  "https://cdnjs.cloudflare.com/ajax/libs/chess.js/0.10.3/chess.min.js"
];

self.addEventListener("install", (event) => {{
  self.skipWaiting();
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(CORE_ASSETS).catch(() => {{}}))
  );
}});

self.addEventListener("activate", (event) => {{
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
}});

self.addEventListener("fetch", (event) => {{
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);

  // Skip GitHub API calls (always live network)
  if (url.hostname === "api.github.com") return;

  // Network-first for HTML & monthly review shards so GitHub Actions updates show immediately
  const isDynamic = req.mode === "navigate" || url.pathname.endsWith(".html") || url.pathname.includes("/reviews/");
  if (isDynamic) {{
    event.respondWith(
      fetch(req)
        .then((res) => {{
          if (res && res.status === 200) {{
            const copy = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(req, copy)).catch(() => {{}});
          }}
          return res;
        }})
        .catch(() => caches.match(req).then((hit) => hit || caches.match("./index.html")))
    );
    return;
  }}

  // Cache-first with background refresh for icons, manifest, CDN scripts
  event.respondWith(
    caches.match(req).then((cached) => {{
      const networkFetch = fetch(req)
        .then((res) => {{
          if (res && res.status === 200) {{
            const copy = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(req, copy)).catch(() => {{}});
          }}
          return res;
        }})
        .catch(() => cached);
      return cached || networkFetch;
    }})
  );
}});
"""
    sw_path = out_dir / "sw.js"
    sw_path.write_text(sw_code, encoding="utf-8")

    return [icon_192, icon_512, icon_mask, manifest_path, sw_path]
