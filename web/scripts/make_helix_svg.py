"""Generate the decorative particle helix used as the app background.

Writes web/public/assets/helix.svg: two strands of small cubes,
triangles and dots running from orange (left) through magenta to violet
(right), ending in a few connected "molecule" nodes. Deterministic (fixed
seed), standard library only.

    python web/scripts/make_helix_svg.py
"""
import math
import random
from pathlib import Path

W, H = 1200, 520
OUT = Path(__file__).resolve().parents[1] / "public" / "assets" / "helix.svg"

ORANGE = (243, 102, 51)
MAGENTA = (194, 24, 122)
VIOLET = (106, 43, 194)


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def colour_at(x):
    """Orange for the first ~55 %, then magenta, then violet."""
    t = x / W
    if t < 0.55:
        c = ORANGE
    elif t < 0.8:
        c = mix(ORANGE, MAGENTA, (t - 0.55) / 0.25)
    else:
        c = mix(MAGENTA, VIOLET, (t - 0.8) / 0.2)
    return "#%02x%02x%02x" % c


def shape(x, y, s, fill, rnd):
    kind = rnd.random()
    rot = rnd.uniform(0, 90)
    op = rnd.uniform(0.55, 1.0)
    if kind < 0.6:  # cube-ish square
        return (f'<rect x="{x - s / 2:.1f}" y="{y - s / 2:.1f}" width="{s:.1f}" height="{s:.1f}" rx="{s * 0.18:.1f}" '
                f'fill="{fill}" opacity="{op:.2f}" transform="rotate({rot:.0f} {x:.1f} {y:.1f})"/>')
    if kind < 0.8:  # triangle
        p = [(x, y - s * 0.6), (x + s * 0.55, y + s * 0.4), (x - s * 0.55, y + s * 0.4)]
        pts = " ".join(f"{a:.1f},{b:.1f}" for a, b in p)
        return f'<polygon points="{pts}" fill="{fill}" opacity="{op:.2f}" transform="rotate({rot:.0f} {x:.1f} {y:.1f})"/>'
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{s * 0.45:.1f}" fill="{fill}" opacity="{op:.2f}"/>'


def main():
    rnd = random.Random(2027)
    parts = []
    # Two strands of a helix drifting diagonally upwards to the right.
    for strand in (0, math.pi):
        for i in range(520):
            x = rnd.uniform(-20, W * 0.86)
            centre = H * 0.72 - x * 0.28
            phase = x / 150 + strand
            amp = 95
            y = centre + math.sin(phase) * amp + rnd.gauss(0, 14)
            depth = (math.cos(phase) + 1) / 2  # 0 = back, 1 = front
            s = 4 + depth * 9 + rnd.uniform(-1.5, 1.5)
            if rnd.random() < 0.18:  # loose particles around the strand
                y += rnd.gauss(0, 45)
                s *= 0.6
            parts.append((depth, shape(x, y, max(s, 2.5), colour_at(x), rnd)))
    # Rungs between the strands, faint.
    rungs = []
    for k in range(0, int(W * 0.8), 38):
        x = k + 10
        centre = H * 0.72 - x * 0.28
        y1 = centre + math.sin(x / 150) * 95
        y2 = centre + math.sin(x / 150 + math.pi) * 95
        rungs.append(f'<line x1="{x}" y1="{y1:.1f}" x2="{x}" y2="{y2:.1f}" stroke="{colour_at(x)}" stroke-width="1.2" opacity="0.18"/>')
    # Molecule network at the right end.
    nodes = [(1010, 210, 26, VIOLET), (1100, 120, 18, MAGENTA), (1150, 260, 30, MAGENTA),
             (1060, 330, 16, ORANGE), (1170, 60, 14, VIOLET), (960, 120, 12, MAGENTA)]
    links = [(0, 1), (0, 2), (0, 3), (1, 4), (1, 2), (0, 5), (2, 3)]
    net = [f'<line x1="{nodes[a][0]}" y1="{nodes[a][1]}" x2="{nodes[b][0]}" y2="{nodes[b][1]}" '
           f'stroke="#8a7fa0" stroke-width="1.5" opacity="0.45"/>' for a, b in links]
    for x, y, r, c in nodes:
        fill = "#%02x%02x%02x" % c
        pts = " ".join(f"{x + r * math.cos(math.radians(60 * i + 30)):.1f},{y + r * math.sin(math.radians(60 * i + 30)):.1f}"
                       for i in range(6))
        net.append(f'<polygon points="{pts}" fill="{fill}" opacity="0.9"/>')
        net.append(f'<polygon points="{pts}" fill="#fff" opacity="0.18" transform="translate({-r * 0.2:.1f} {-r * 0.2:.1f}) scale(1)"/>')

    parts.sort(key=lambda p: p[0])  # back to front
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">'
           + "".join(rungs) + "".join(p for _, p in parts) + "".join(net) + "</svg>\n")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(svg, encoding="utf-8")
    print(f"wrote {OUT} ({len(svg) // 1024} KB, {len(parts)} particles)")


if __name__ == "__main__":
    main()
