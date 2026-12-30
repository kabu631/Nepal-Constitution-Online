"""Draw the homepage cover: a book standing in perspective, with the flag of Nepal wrapping onto its spine.

    python scripts/make_cover.py      # writes frontend/public/cover.svg

The flag follows the method in Schedule 1 of the Constitution, step by step; names such as H, L and M are the Schedule's own.
This is an illustration made for this site, not the cover of the official publication.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import uharfbuzz as hb
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.ttLib import TTCollection

ROOT = Path(__file__).resolve().parents[1]
CRIMSON, BLUE, INK = "#c8102e", "#003893", "#123a78"


def flag() -> dict:
    """Points of the flag for AB = 1, A at (0, 0), y upwards."""
    A, B, C, D = map(np.array, [(0., 0.), (1., 0.), (0., 4 / 3), (0., 1.)])
    E = B + (D - B) / np.linalg.norm(D - B)
    F, G = np.array([0, E[1]]), np.array([1, E[1]])
    J = (C + F) / 2
    Hx = 1 / 4
    L = np.array([Hx, J[1]])
    M = np.array([Hx, J[1] + (G[1] - J[1]) * Hx])
    n = np.array([1, 1]) / math.sqrt(2)  # BD is the line x + y = 1
    N = M - np.array([0, abs(1 - M.sum()) / math.sqrt(2)])
    LN = L[1] - N[1]
    MQ = math.sqrt(LN**2 - (L[1] - M[1]) ** 2)
    NM = M[1] - N[1]
    # R and S: circle about L (radius LN) meets circle about N (radius NM)
    d = LN
    a = (NM**2 - LN**2 + d**2) / (2 * d)
    T, TS = np.array([Hx, N[1] + a]), math.sqrt(NM**2 - a**2)
    TM, TN, MN = M[1] - T[1], T[1] - N[1], NM
    W = np.array([Hx, F[1] / 2])
    arc = lambda c, r, a0, a1, k=60: [c + r * np.array([math.cos(t), math.sin(t)]) for t in np.linspace(a0, a1, k)]
    lower_l = math.atan2(M[1] - L[1], -MQ), math.atan2(M[1] - L[1], MQ)
    crescent = arc(M, MQ, math.pi, 2 * math.pi) + arc(L, LN, lower_l[1], lower_l[0] if lower_l[0] < lower_l[1] else lower_l[0] - 2 * math.pi)
    inner, outer = sorted((TS, TM))
    star = [T + r * np.array([math.cos(t), math.sin(t)]) for i in range(17) for t, r in [(math.pi * i / 16, outer if i % 2 else inner)]]
    star += arc(T, inner, math.pi, 2 * math.pi, 30)
    sun = [W + r * np.array([math.sin(t), math.cos(t)]) for i in range(24) for t, r in [(2 * math.pi * i / 24, MN if i % 2 else LN)]]
    outline = [A, B, E, G, C]
    # the border: every side moved outwards by TN, the corners kept sharp
    border = []
    for i, p in enumerate(outline):
        u, v = p - outline[i - 1], outline[(i + 1) % 5] - p
        nu, nv = (np.array([w[1], -w[0]]) / np.linalg.norm(w) for w in (u, v))
        border.append(np.linalg.solve(np.array([nu, nv]), np.array([nu @ p + TN, nv @ p + TN])))
    return {"border": border, "field": outline, "crescent": crescent, "star": star, "sun": sun, "TN": TN}


# ---- the book: 15 wide, 21 high, 2.6 thick; the front cover lies in z = 0 and the spine at x = 0

WIDE, HIGH, THICK, ROUND = 15.0, 21.0, 2.8, 0.42


def rotation(yaw: float, pitch: float, roll: float) -> np.ndarray:
    y, p, r = map(math.radians, (yaw, pitch, roll))
    Ry = np.array([[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]])
    Rx = np.array([[1, 0, 0], [0, math.cos(p), -math.sin(p)], [0, math.sin(p), math.cos(p)]])
    Rz = np.array([[math.cos(r), -math.sin(r), 0], [math.sin(r), math.cos(r), 0], [0, 0, 1]])
    return Rz @ Rx @ Ry


R, EYE = rotation(31, -27, 6), 46.0


def project(x: float, y: float, z: float) -> tuple[float, float]:
    q = R @ np.array([x - WIDE / 2, y - HIGH / 2, z + THICK / 2])
    k = EYE / (EYE - q[2])
    return q[0] * k * 40, -q[1] * k * 40


def surface(u: float, v: float) -> tuple[float, float]:
    """A point of the wrapped cover: u >= 0 on the front, u < 0 round the spine."""
    if u >= 0:
        return project(u, v, 0)
    s = min(-u / THICK, 1)
    return project(-ROUND * math.sin(math.pi * s), v, -THICK * s)


def path(points, close=True) -> str:
    return "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in points) + ("Z" if close else "")


def fine(points, k=24):
    """Long straight sides are cut up, because they bend where the cover turns onto the spine."""
    out = []
    for i, p in enumerate(points):
        q = points[(i + 1) % len(points)]
        steps = k if math.dist(p, q) > 0.6 else 1
        out += [np.asarray(p) + (np.asarray(q) - np.asarray(p)) * j / steps for j in range(steps)]
    return out


_fonts = {f["name"].getDebugName(4): f for f in TTCollection("C:/Windows/Fonts/Nirmala.ttc").fonts}


def text(words: str, middle: float, base: float, width: float, tall: float | None = None) -> str:
    """The outline of a line of text, shaped by HarfBuzz and laid on the front cover."""
    font = _fonts["Nirmala UI Bold"]
    import io
    buf = io.BytesIO()
    font.save(buf)
    face = hb.Face(buf.getvalue())
    b = hb.Buffer()
    b.add_str(words)
    b.guess_segment_properties()
    hb.shape(hb.Font(face), b)
    glyphs, order = font.getGlyphSet(), font.getGlyphOrder()
    total = sum(p.x_advance for p in b.glyph_positions)
    k = width / total
    ky = tall / 1000 if tall else k
    out, pen_x = [], 0
    for info, pos in zip(b.glyph_infos, b.glyph_positions):
        pen = DecomposingRecordingPen(glyphs)
        glyphs[order[info.codepoint]].draw(pen)
        at = lambda p: "{:.1f} {:.1f}".format(*surface(middle - width / 2 + (pen_x + pos.x_offset + p[0]) * k, base + (pos.y_offset + p[1]) * ky))
        for op, args in pen.value:
            if op == "moveTo":
                out.append("M" + at(args[0]))
            elif op == "lineTo":
                out.append("L" + at(args[0]))
            elif op == "qCurveTo":
                off = list(args[:-1])
                for i, c in enumerate(off):
                    end = args[-1] if i == len(off) - 1 else ((c[0] + off[i + 1][0]) / 2, (c[1] + off[i + 1][1]) / 2)
                    out.append(f"Q{at(c)} {at(end)}")
            elif op == "curveTo":
                out.append("C" + " ".join(at(a) for a in args))
            elif op in ("closePath", "endPath"):
                out.append("Z")
        pen_x += pos.x_advance
    return "".join(out)


def main() -> None:
    f = flag()
    size, left, bottom = 7.55, -1.25, 9.35  # AB in book units; where point A stands
    on = lambda pts: [surface(left + p[0] * size, bottom + p[1] * size) for p in fine([np.asarray(q) for q in pts])]
    board, inset = 0.22, 0.35
    spine = [surface(-THICK * i / 30, HIGH) for i in range(31)] + [surface(-THICK * i / 30, 0) for i in range(30, -1, -1)]
    front = [surface(*p) for p in ((0, 0), (WIDE, 0), (WIDE, HIGH), (0, HIGH))]
    under = [project(*p) for p in ((0, 0, 0), (WIDE, 0, 0), (WIDE, 0, -THICK), (0, 0, -THICK))]
    under = under[:3] + [surface(-THICK * i / 30, 0) for i in range(30, -1, -1)]
    pages = [project(*p) for p in ((0.1, inset, -board), (WIDE - inset, inset, -board), (WIDE - inset, inset, -THICK + board), (0.1, inset, -THICK + board))]
    back = [project(*p) for p in ((0, 0, -THICK + board), (WIDE, 0, -THICK + board), (WIDE, 0, -THICK), (0, 0, -THICK))]
    lip = [project(*p) for p in ((0, 0, 0), (WIDE, 0, 0), (WIDE, 0, -board), (0, 0, -board))]
    leaves = "".join(path([project(0.1, inset, z), project(WIDE - inset, inset, z)], False) for z in np.linspace(-board - .15, -THICK + board + .15, 9))
    everything = np.array(spine + front + under)
    x0, y0 = everything.min(0) - 14
    x1, y1 = everything.max(0) + 14
    y1 += 16
    foot = [project(1, 0, -THICK), project(WIDE, 0, -THICK), project(WIDE, 0, 0), project(0, 0, 0)]
    shadow = [(x + 4, y + 12) for x, y in foot]
    hinge = [surface(.55, 0), surface(.55, HIGH)]
    title = text("नेपालको संविधान", 7.9, 6.25, 12.2)
    english = text("CONSTITUTION OF NEPAL", 7.9, 3.75, 12.2)
    year = text("२०७२", 7.9, 1.35, 3.6)
    a, b = surface(0, HIGH), surface(WIDE, 0)
    s0, s1 = surface(-THICK, HIGH / 2), surface(0, HIGH / 2)
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0:.0f} {y0:.0f} {x1 - x0:.0f} {y1 - y0:.0f}" width="{x1 - x0:.0f}" height="{y1 - y0:.0f}">
<defs>
<linearGradient id="c" gradientUnits="userSpaceOnUse" x1="{a[0]:.0f}" y1="{a[1]:.0f}" x2="{b[0]:.0f}" y2="{b[1]:.0f}"><stop stop-color="#d9e6ea"/><stop offset=".55" stop-color="#f4f9fa"/><stop offset="1" stop-color="#dfeaed"/></linearGradient>
<linearGradient id="s" gradientUnits="userSpaceOnUse" x1="{s0[0]:.0f}" y1="{s0[1]:.0f}" x2="{s1[0]:.0f}" y2="{s1[1]:.0f}"><stop stop-color="#12233a" stop-opacity=".5"/><stop offset=".45" stop-color="#12233a" stop-opacity=".12"/><stop offset=".8" stop-color="#12233a" stop-opacity=".2"/><stop offset="1" stop-color="#12233a" stop-opacity=".34"/></linearGradient>
<linearGradient id="l" gradientUnits="userSpaceOnUse" x1="{a[0]:.0f}" y1="{a[1]:.0f}" x2="{b[0]:.0f}" y2="{b[1]:.0f}"><stop stop-color="#fff" stop-opacity=".07"/><stop offset=".4" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#0c1f36" stop-opacity=".07"/></linearGradient>
<filter id="b" x="-20%" y="-60%" width="140%" height="260%"><feGaussianBlur stdDeviation="8"/></filter>
</defs>
<path d="{path(shadow)}" fill="#0c1626" opacity=".38" filter="url(#b)"/>
<path d="{path(under)}" fill="#b9a988"/>
<path d="{path(back)}" fill="#a9bac1"/>
<path d="{path(pages)}" fill="#efe4c9"/>
<path d="{leaves}" stroke="#c9b78e" stroke-width=".9" fill="none"/>
<path d="{path(lip)}" fill="#aebfc6"/>
<path d="{path(spine)}" fill="#e4edf0" stroke="#8fa3ad" stroke-width="1"/>
<path d="{path(front)}" fill="url(#c)" stroke="#8fa3ad" stroke-width="1" stroke-linejoin="round"/>
<path d="{path(on(f["border"]))}" fill="{BLUE}"/>
<path d="{path(on(f["field"]))}" fill="{CRIMSON}"/>
<path d="{path(on(f["crescent"]))}{path(on(f["star"]))}{path(on(f["sun"]))}" fill="#fff" fill-rule="nonzero"/>
<path d="{path(spine)}" fill="url(#s)"/>
<path d="{path(hinge, False)}" stroke="#12233a" stroke-opacity=".16" stroke-width="3" fill="none"/>
<path d="{path(front)}" fill="url(#l)"/>
<path d="{title}{english}{year}" fill="{INK}"/>
</svg>
'''
    out = ROOT / "frontend" / "public" / "cover.svg"
    out.write_text(svg, encoding="utf-8")
    print(f"{out.relative_to(ROOT)}: {x1 - x0:.0f} x {y1 - y0:.0f}, {out.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
