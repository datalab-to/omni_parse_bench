"""Draw the README's two charts, headline against latency and headline against price, as
docs/assets/latency.svg and docs/assets/cost.svg.

    python scripts/charts.py

POINTS holds each plotted system: its headline (the README's results table), its median seconds per page
and its price per 1,000 pages. Update it with the table, then run this again.
"""

import math
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "docs" / "assets"

# (name, headline, median seconds per page, USD per 1,000 pages, kind, timing)
# kind: "datalab", "test" (used in creating and verifying tests; drawn hollow) or "other".
# timing: "html" (median of successful, unretried HTML calls) or "page" (the full page: HTML plus layout when
# requested, failures and retries included).
POINTS = [
    ("Gemini 4 Argon", 95.50, 23.3, 49.91, "other", "page"),
    ("Gemini 4 Carbon", 95.26, 28.9, 58.66, "other", "page"),
    ("Datalab accurate", 94.42, 14.75, 7.50, "datalab", "html"),
    ("Datalab balanced", 93.41, 9.65, 3.00, "datalab", "html"),
    ("Gemini 3.8 Flash", 92.15, 21.1, 37.08, "test", "html"),
    ("GPT-6.1 Sol", 91.50, 18.5, 30.95, "other", "page"),
    ("Reducto", 90.25, 6.0, 10.00, "other", "html"),
    ("LlamaParse", 90.47, 32.95, 31.25, "other", "html"),
    ("Claude Opus 5.5", 90.00, 18.5, 68.45, "test", "page"),
    ("Mistral OCR", 89.24, 2.9, 4.00, "other", "html"),
    ("Claude Sonnet 5.5", 88.39, 12.2, 34.30, "test", "html"),
    ("GPT-5.6 Sol", 87.70, 29.2, 94.49, "other", "html"),
    ("Extend", 83.02, 12.7, 33.75, "other", "html"),
    ("Azure", 82.80, 2.4, 5.00, "other", "html"),
]

W, H = 760, 497
LEFT, RIGHT, TOP, BOTTOM = 64, 610, 92, 412
Y0, Y1 = 80, 100
BLUE, INK, MUTED, FAINT, GRID, BG = "#001dbe", "#3a3d44", "#595e66", "#9a9fa7", "#e9ebf0", "#f9fafd"

STYLE = """<style>@import url('https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600&amp;family=Geist+Mono:wght@400;500&amp;display=swap');
/* Datalab design system tokens, converted from
   oklch to hex so the figures render identically outside a browser. The system is light-only;
   this guard stops a viewer's auto dark mode inverting them on its own. */
:root{color-scheme:only light}
text{font-family:Geist,ui-sans-serif,system-ui,sans-serif;fill:#0f1217}
.h2{font-weight:500;font-size:18px;letter-spacing:-.09px;font-feature-settings:"ss01" 1}
.cap{font-size:13px;fill:#595e66}
.nm{font-family:"Geist Mono",ui-monospace,"SF Mono",Menlo,monospace;font-size:12.5px;fill:#3a3d44}
.num{font-family:"Geist Mono",ui-monospace,"SF Mono",Menlo,monospace;font-size:12px;fill:#3a3d44;
  font-feature-settings:"tnum" 1}
.halo{paint-order:stroke;stroke:#f9fafd;stroke-width:5px;stroke-linejoin:round}
</style>"""


def y(headline: float) -> float:
    return BOTTOM - (headline - Y0) / (Y1 - Y0) * (BOTTOM - TOP)


def frontier(x, value) -> list[tuple[float, float]]:
    """The best headline at each value or less, as a staircase of (x, y) points out to the right edge."""
    best, stair = -1.0, []
    for p in sorted(POINTS, key=lambda p: (value(p), -p[1])):
        if p[1] > best:
            px = x(value(p))
            if stair:
                stair.append((px, stair[-1][1]))
            stair.append((px, y(p[1])))
            best = p[1]
    stair.append((RIGHT, stair[-1][1]))
    return stair


LABEL_SPOTS = (
    (9, 4, "start"),
    (-9, 4, "end"),
    (9, -9, "start"),
    (9, 16, "start"),
    (-9, -9, "end"),
    (-9, 16, "end"),
)


def label_spot(cx: float, cy: float, width: float, boxes: list[tuple[float, float, float, float]]):
    """The first spot of LABEL_SPOTS (right, left, above, below) for a label of `width` beside the point
    (cx, cy) that overlaps no box in `boxes`, else the last spot: (dx, dy, anchor, box)."""
    for dx, dy, anchor in LABEL_SPOTS:
        lx = cx + dx if anchor == "start" else cx + dx - width
        box = (lx, cy + dy - 11, lx + width, cy + dy + 3)
        inside = box[0] >= LEFT + 2 and box[2] <= W - 4
        if inside and not any(
            box[0] < b[2] and b[0] < box[2] and box[1] < b[3] and b[1] < box[3] for b in boxes
        ):
            break
    return dx, dy, anchor, box


def chart(title: str, caption: str, xlabel: str, xs: list[tuple[float, str]], x, value) -> str:
    """One chart: gridlines, ticks `xs` (value, label), the points at x(value(point)), their frontier and
    labels."""
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
        'font-size="15" role="img" '
        f'aria-label="{title}">',
        STYLE,
        f'<rect width="{W}" height="{H}" fill="{BG}" />',
        f'<text class="h2" x="24" y="38">{title}</text>',
        f'<text class="cap" x="24" y="60">{caption}</text>',
    ]
    for h in range(Y0, Y1 + 1, 5):
        out += [
            f'<line x1="{LEFT}" x2="{RIGHT}" y1="{y(h):.1f}" y2="{y(h):.1f}" stroke="{GRID}" />',
            f'<text class="num" x="{LEFT - 8}" y="{y(h) + 4:.1f}" text-anchor="end">{h}</text>',
        ]
    for v, label in xs:
        out += [
            f'<line x1="{x(v):.1f}" x2="{x(v):.1f}" y1="{TOP}" y2="{BOTTOM}" stroke="{GRID}" />',
            f'<text class="num" x="{x(v):.1f}" y="{BOTTOM + 18}" text-anchor="middle">{label}</text>',
        ]
    out += [
        f'<text class="cap" x="{(LEFT + RIGHT) / 2:.0f}" y="452" text-anchor="middle">{xlabel}</text>',
        '<text class="cap" transform="translate(20 252) rotate(-90)" text-anchor="middle">headline</text>',
    ]
    stair = frontier(x, value)
    pts = " ".join(f"{a:.1f},{b:.1f}" for a, b in stair)
    out.append(
        f'<polyline points="{pts}" fill="none" stroke="{MUTED}" stroke-width="1.5" stroke-dasharray="4 3" />'
    )
    boxes = [(x(value(p)) - 6, y(p[1]) - 6, x(value(p)) + 6, y(p[1]) + 6) for p in POINTS]
    # Note: the frontier's segments too, so no label sits on the dashed line.
    boxes += [
        (min(a[0], b[0]) - 2, min(a[1], b[1]) - 2, max(a[0], b[0]) + 2, max(a[1], b[1]) + 2)
        for a, b in zip(stair, stair[1:], strict=False)
    ]
    for p in sorted(POINTS, key=lambda p: -p[1]):
        name, headline, kind = p[0], p[1], p[4]
        cx, cy = x(value(p)), y(headline)
        label = name + ("*" if kind == "test" else "")
        cls, colour = ("cap", FAINT) if kind == "test" else ("nm", BLUE if kind == "datalab" else INK)
        width = len(label) * (6.6 if cls == "cap" else 7.6)
        dx, dy, anchor, box = label_spot(cx, cy, width, boxes)
        boxes.append(box)
        dot = (
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4.5" fill="{BG}" stroke="{FAINT}" stroke-width="1.5" />'
            if kind == "test"
            else f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="5" fill="{colour}" />'
        )
        style = f' style="fill:{colour}"' if colour != INK else ""
        out.append(
            f'<g data-model="{name}" data-headline="{headline}">'
            f"<title>{name}: headline {headline:.2f}</title>{dot}"
            f'<text class="{cls} halo" x="{cx + dx:.1f}" y="{cy + dy:.1f}" text-anchor="{anchor}"{style}>'
            f"{label}</text></g>"
        )
    out.append(
        '<text class="cap" x="24" y="486">* Used in creating and verifying at least some tests.</text>'
    )
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main() -> None:
    def lat(s):
        return LEFT + s / 35 * (RIGHT - LEFT)

    (ASSETS / "latency.svg").write_text(
        chart(
            "Headline against latency",
            "Median seconds per page",
            "median seconds per page",
            [(v, str(v)) for v in range(0, 36, 5)],
            lat,
            lambda p: p[2],
        )
    )

    def cost(c):
        return LEFT + math.log10(c) / 2 * (RIGHT - LEFT)

    (ASSETS / "cost.svg").write_text(
        chart(
            "Headline against cost",
            "Price per 1,000 pages",
            "dollars per 1,000 pages, log scale",
            [(v, str(v)) for v in (1, 2, 5, 10, 20, 50, 100)],
            cost,
            lambda p: p[3],
        )
    )


if __name__ == "__main__":
    main()
