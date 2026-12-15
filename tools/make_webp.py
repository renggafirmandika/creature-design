"""Convert everything in art/raw/** to WebP in art/live/** (same sub-folders).

Usage (from the project root):
    python tools/make_webp.py                    # convert new or changed images only
    python tools/make_webp.py --force            # redo everything
    python tools/make_webp.py --force rathalos   # redo only files whose name contains "rathalos"
    python tools/make_webp.py --keep-specks      # do not remove stray specks (see below)

Output names are lowercase (Spyro.png -> spyro.webp) so paths also work on
GitHub Pages, which is case-sensitive. Transparency is kept.

Speck cleanup: on images with transparency, tiny pieces that are NOT connected
to the main drawing (stray dots or lines left over from editing) are removed.
Only pieces smaller than SPECK_RATIO of the main drawing are removed, and each
one is reported so nothing disappears silently. Your raw file is never changed.
"""
import sys
from collections import deque
from pathlib import Path
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
RAW, LIVE = ROOT / "art" / "raw", ROOT / "art" / "live"
MAX_W = 1600          # longest side in pixels; plenty for a full-screen creature
QUALITY = 85
SPECK_RATIO = 0.0025  # a loose piece smaller than 0.25% of the main drawing counts as a speck
EXTS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}

Image.MAX_IMAGE_PIXELS = None   # allow very large source art

args = sys.argv[1:]
force = "--force" in args
keep_specks = "--keep-specks" in args
names = [a.lower() for a in args if not a.startswith("--")]


def remove_specks(im):
    """Return (image, report). Clears small disconnected pieces of an RGBA image."""
    px = np.array(im)
    opaque = px[:, :, 3] > 8
    h, w = opaque.shape
    seen = np.zeros_like(opaque)
    comps = []
    for y0, x0 in zip(*np.nonzero(opaque)):
        if seen[y0, x0]:
            continue
        seen[y0, x0] = True
        q, pts = deque([(y0, x0)]), []
        while q:
            y, x = q.popleft()
            pts.append((y, x))
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    yy, xx = y + dy, x + dx
                    if 0 <= yy < h and 0 <= xx < w and opaque[yy, xx] and not seen[yy, xx]:
                        seen[yy, xx] = True
                        q.append((yy, xx))
        comps.append(pts)
    if len(comps) < 2:
        return im, []
    biggest = max(len(c) for c in comps)
    report = []
    for pts in comps:
        if len(pts) < biggest * SPECK_RATIO:
            ys, xs = zip(*pts)
            px[ys, xs, 3] = 0
            report.append(f"{len(pts)} px at x {min(xs)}-{max(xs)}, y {min(ys)}-{max(ys)}")
    return Image.fromarray(px, "RGBA"), report


done = 0
for src in sorted(RAW.rglob("*")):
    if src.suffix.lower() not in EXTS:
        continue
    if names and not any(n in src.stem.lower() for n in names):
        continue
    out = LIVE / src.relative_to(RAW).with_name(src.stem.lower().replace(" ", "-") + ".webp")
    if not force and out.exists() and out.stat().st_mtime >= src.stat().st_mtime:
        continue
    out.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        im.load()
        w, h = im.size
        if max(w, h) > MAX_W:
            k = MAX_W / max(w, h)
            im = im.resize((round(w * k), round(h * k)), Image.LANCZOS)
        im = im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") or "transparency" in im.info else "RGB")
        removed = []
        if im.mode == "RGBA" and not keep_specks:
            im, removed = remove_specks(im)
        im.save(out, "WEBP", quality=QUALITY, method=6)
    print(f"{src.relative_to(ROOT)}  {src.stat().st_size/1e6:.1f} MB  ->  {out.relative_to(ROOT)}  {out.stat().st_size/1e3:.0f} KB  ({im.size[0]}x{im.size[1]})")
    for r in removed:
        print(f"    removed stray speck: {r}")
    done += 1
print(f"{done} converted")
