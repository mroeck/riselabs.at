#!/usr/bin/env python3
"""Rebuild a publication's first page from two browser screenshots.

A publication tile looks better with the real first page on it than with a
generated placeholder. The environment the site is edited in has no route to
a publisher, so the page cannot be fetched and rendered here. What it can do
is drive a browser, screenshot the PDF viewer and reassemble the page from
what was on screen. This does the reassembling.

Take two screenshots of the viewer, full resolution, with the page on screen
at a zoom where it is wider than about 500 pixels:

  1. scrolled to the top of the page
  2. scrolled down a little, enough that the foot of the page is visible

Park the mouse pointer outside the page first, on the viewer's backdrop. The
pointer is drawn into the screenshot and would otherwise end up printed on
the thumbnail. Then:

    python3 grab-title-page.py top.png bottom.png \\
        assets/img/pubs/<slug>-title.webp

Everything is found by subtracting the viewer's backdrop colour rather than
by looking for white, because a title page carries dark text, and a report
cover is often dark all over.

Check the aspect ratio it prints. Near 1.41 means a whole A4 page came back.
A long way off that, with no reason for it, means one of the screenshots was
missing part of the page and the result should not be used.

Record where the image came from. Every title page on the site carries a
`thumbnail_credit`, and the licence belongs in it: only take a page from a
publication that carries an open licence.
"""
import sys
import numpy as np
from PIL import Image

TOL = 8         # how close a pixel must be to the backdrop to count as it
MAX_W = 1600    # a page wider than this is not a page
MIN_W = 200
OUT = (600, 800)


def backdrop_of(a):
    """The viewer's flat background colour, from the frame's left edge well
    below the toolbar. The left edge only: the right one carries the
    scrollbar, which is near-white and would skew the median."""
    h = a.shape[0]
    return np.median(a[int(h * .55):int(h * .95), :8].reshape(-1, 3), axis=0)


def is_backdrop(a, bg):
    return (np.abs(a.astype(np.int32) - bg) <= TOL).all(axis=2)


def runs_of(flags, close=0):
    """[(start, end)] for each unbroken run of True, in order. `close` joins
    runs separated by a gap that small, which keeps the one-pixel seam left
    by pasting two frames together from cutting a page in half. The gap
    between two PDF pages is several pixels, so it survives."""
    out, start, running = [], 0, False
    for i, v in enumerate(np.append(np.asarray(flags), False)):
        if v and not running:
            running, start = True, i
        elif not v and running:
            running = False
            if out and start - out[-1][1] <= close:
                out[-1] = (out[-1][0], i)
            else:
                out.append((start, i))
    return out


def viewer_rows(a, bg):
    """Rows of the scrolling area, with the toolbar cut off. The toolbar
    spans the full width, so the frame's outer columns are not backdrop
    there, and are backdrop everywhere below it."""
    rows = np.where(is_backdrop(a[:, :8], bg).mean(axis=1) > .9)[0]
    if len(rows) == 0:
        raise SystemExit("could not find the viewer area: is a PDF on screen?")
    return int(rows[0]), int(rows[-1]) + 1


def page_columns(a, bg):
    """x-range of the page: the longest unbroken run of columns that are not
    mostly backdrop. Longest, so that the scrollbar down the right edge, also
    not backdrop, cannot stretch the page out to the frame's edge."""
    h = a.shape[0]
    frac = is_backdrop(a[int(h * .05):int(h * .95)], bg).mean(axis=0)
    found = runs_of(frac < .5)
    if not found:
        raise SystemExit("no page found against the backdrop")
    return max(found, key=lambda r: r[1] - r[0])


def scroll_offset(top, bot, strip_h=160):
    """How far `bot` is scrolled past `top`, by matching a strip of the one
    in the other. Returns the offset and the match's mean absolute error."""
    h = top.shape[0]
    probe = bot[40:40 + strip_h].astype(np.int32)
    best, best_err = 0, None
    for off in range(h - strip_h):
        err = np.abs(top[off:off + strip_h].astype(np.int32) - probe).mean()
        if best_err is None or err < best_err:
            best, best_err = off, err
    return best - 40, best_err


def main(top_path, bot_path, out_path):
    top = np.asarray(Image.open(top_path).convert("RGB"))
    bot = np.asarray(Image.open(bot_path).convert("RGB"))
    if top.shape != bot.shape:
        raise SystemExit(f"the two frames differ in size: {top.shape} vs {bot.shape}")

    bg = backdrop_of(top)
    if bg.mean() > 244:
        raise SystemExit("the frame's left edge looks white, not viewer backdrop")

    v0, v1 = viewer_rows(top, bg)
    top, bot = top[v0:v1], bot[v0:v1]

    x0, x1 = page_columns(top, bg)
    if not MIN_W < x1 - x0 < MAX_W:
        raise SystemExit(f"a page {x1 - x0}px wide is not plausible")
    tcol, bcol = top[:, x0:x1], bot[:, x0:x1]

    delta, err = scroll_offset(tcol, bcol)
    if delta <= 0:
        raise SystemExit(
            f"the second frame is not scrolled past the first (offset {delta}). "
            "Take it again, further down the page.")
    print(f"viewer rows {v0}-{v1}, page columns {x0}-{x1} "
          f"({x1 - x0}px wide), scrolled {delta}px, match error {err:.2f}")

    # Paste the second frame a few rows in. Its topmost row carries the
    # viewer's own edge shading, and laid straight over the first frame that
    # row shows up as a line ruled across the finished page.
    skip = 6
    h = tcol.shape[0]
    canvas = np.zeros((h + delta, x1 - x0, 3), dtype=np.uint8)
    canvas[:h] = tcol
    canvas[delta + skip:delta + h] = bcol[skip:]

    # The first long run of non-backdrop rows is page one. First to last
    # instead would swallow the gap below it and the top of page two. Runs
    # under 200 rows are JPEG noise along a page border.
    found = [r for r in runs_of(is_backdrop(canvas, bg).mean(axis=1) < .5, close=4)
             if r[1] - r[0] > 200]
    if not found:
        raise SystemExit("no page survived the stitching")
    page = canvas[found[0][0]:found[0][1]]

    ph, pw = page.shape[:2]
    print(f"page {pw}x{ph}, ratio {ph / pw:.3f} (A4 is 1.414)")

    Image.fromarray(page).resize(OUT, Image.LANCZOS).save(
        out_path, "WEBP", quality=88, method=6)
    print(f"wrote {out_path}")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
