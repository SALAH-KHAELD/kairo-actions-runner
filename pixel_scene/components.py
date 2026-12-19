"""Reusable HUD parts. Every archetype composes from these.

Nothing here is scene-specific: the caption, the badge, the live HUD panel, the
phase bar, the firing-order row, callouts, the title card, the frame and the
watermark are the channel's furniture. An archetype supplies values only.
"""

import html
import re

from design_system import (PALETTE as P, TYPE, LAYOUT, LOGICAL_W, PHASES, STROKE)
import bitmap_font as bf
import svgkit as K

OUT_HALO = P["ink_950"]


# ------------------------------------------------------------------ text bits

def _esc(s):
    return html.escape(str(s), quote=False)


def caption_html(runs, size=None, line=None):
    """Turn a caption string with *amber* and **strong** markers into HTML."""
    size = size or TYPE["caption"][1]
    line = line or TYPE["caption"][4]
    if isinstance(runs, list):          # already split into runs
        parts = []
        for r in runs:
            t = _esc(r.get("text", ""))
            kind = r.get("em") or r.get("style") or ""
            parts.append('<span class="%s">%s</span>' % (kind, t) if kind else t)
        body = "".join(parts)
    else:
        raw = _esc(str(runs))
        body = re.sub(r"\*\*(.+?)\*\*", r'<span class="strong">\1</span>', raw)
        body = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)",
                      r'<span class="em">\1</span>', body)
    return ('<div class="cap" style="font-size:%spx;line-height:%spx">%s</div>'
            % (K.f(size), K.f(line), body))


def header_block(caption, badge, top=None, opacity=1.0, rise=0.0):
    """Arabic caption + English badge underneath, both centred. HTML so the
    badge box sizes itself and the caption wraps by itself."""
    top = LAYOUT["caption_top"] if top is None else top
    badge_html = ""
    if badge:
        badge_html = '<div class="badge">%s</div>' % _esc(badge)
    return (
        '<foreignObject x="0" y="%s" width="%d" height="120" opacity="%s">'
        '<div xmlns="http://www.w3.org/1999/xhtml" class="hdr" '
        'style="transform:translateY(%spx)">%s%s</div>'
        '</foreignObject>'
        % (K.f(top + rise), LOGICAL_W, K.f(opacity), K.f(-rise),
           caption_html(caption), badge_html)
    )


def svg_ar(x, y, s, size=12.0, weight=700, fill=None, anchor="middle", opacity=1.0):
    return K.text(x, y, _esc(s), TYPE["phase"][0], size, weight,
                  fill or P["cream"], anchor, opacity=opacity, rtl=True)


# ------------------------------------------------------------------ frame

def frame():
    """Thin inner rule, inset on the 4px grid. Barely visible, does the work."""
    i = LAYOUT["frame_inset"]
    return (
        K.rect(i, i, LOGICAL_W - 2 * i, 640 - 2 * i, "none", P["ink_500"], 1, 0.55)
        + K.rect(i + 1, i + 1, LOGICAL_W - 2 * i - 2, 640 - 2 * i - 2, "none",
                 P["ink_950"], 1, 0.5)
    )


def watermark(text, y=None, opacity=1.0):
    """Channel mark: tiny camera glyph + handle, bottom right."""
    if not text:
        return ""
    y = LAYOUT["watermark_y"] if y is None else y
    s = TYPE["watermark"]
    w = len(text) * (s[1] * 0.66 + s[3])
    icon_x = LOGICAL_W - LAYOUT["frame_inset"] - 6
    icon = (K.rect(icon_x - 9, y - 8, 9, 8, "none", P["cream_dim"], 1)
            + K.circle(icon_x - 4.5, y - 4, 2.0, "none", P["cream_dim"], 1))
    t = K.text(icon_x - 14, y, _esc(text), s[0], s[1], s[2], P["cream_dim"], "end",
               ls=s[3], opacity=opacity)
    return icon + t


# ------------------------------------------------------------------ HUD panel

def hud_panel(x, y, w, graph_h, traces, readings, live=1.0, scan_x=None):
    """The corner HUD: a framed panel, an inset graph well with a dotted grid,
    one or more traces, and a row of big bitmap readings with small labels.

    `traces`   = [(points, colour), ...] already in panel-local coordinates
    `readings` = [(value_text, label_text, colour), ...]
    """
    h = graph_h + LAYOUT["hud_read_h"]
    out = []
    # outer frame: dark panel, 1px light edge, 1px dark inner edge
    out.append(K.rect(x, y, w, h, P["ink_800"]))
    out.append(K.rect(x, y, w, h, "none", P["steel_500"], 1))
    out.append(K.rect(x + 1, y + 1, w - 2, h - 2, "none", P["ink_950"], 1))
    # corner ticks
    for cx, cy, dx, dy in ((x, y, 1, 1), (x + w, y, -1, 1),
                           (x, y + h, 1, -1), (x + w, y + h, -1, -1)):
        out.append(K.line(cx, cy, cx + dx * 5, cy, P["steel_300"], 1, 0.8))
        out.append(K.line(cx, cy, cx, cy + dy * 5, P["steel_300"], 1, 0.8))

    # graph well
    gx, gy, gw, gh = x + 5, y + 4, w - 10, graph_h - 5
    out.append(K.rect(gx, gy, gw, gh, "#030C0D"))
    out.append(K.rect(gx, gy, gw, gh, "none", P["steel_800"], 1))
    # dotted vertical grid
    for i in range(1, 8):
        px = gx + round(i * gw / 8.0)
        out.append(K.line(px, gy + 2, px, gy + gh - 2, P["steel_700"], 1, 0.9, dash="1 3"))
    out.append(K.line(gx + 1, gy + gh - 3, gx + gw - 1, gy + gh - 3, P["steel_700"], 1, 0.9))
    # baseline glow
    out.append(K.line(gx + 1, gy + gh - 3, gx + gw - 1, gy + gh - 3, P["teal_deep"], 1, 0.5))

    for pts, col in traces:
        if len(pts) < 2:
            continue
        d = " ".join("%s,%s" % (K.f(gx + p[0]), K.f(gy + p[1])) for p in pts)
        out.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="1.4" '
                   'stroke-linejoin="miter"/>' % (d, col))
        # the 1px brighter core keeps it readable at 3x
        out.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="0.7" '
                   'opacity="0.55"/>' % (d, P["white"]))

    if scan_x is not None:
        sx = gx + clampf(scan_x, 0, gw)
        out.append(K.line(sx, gy + 1, sx, gy + gh - 2, P["cream"], 1, 0.35))

    # readings
    ry = y + graph_h + 5
    col_w = (w - 12) / float(max(len(readings), 1))
    for i, (val, label, col) in enumerate(readings):
        rx = x + 6 + i * col_w
        out.append(bf.draw(str(val), rx, ry, 2.0, col, "start"))
        vw = bf.measure(str(val), 2.0)
        s = TYPE["hud_label"]
        out.append(K.text(rx + vw + 5, ry + 10, _esc(label), s[0], s[1], s[2],
                          P["steel_200"], "start", ls=s[3]))
    # live dot
    if live > 0:
        out.append(K.rect(x + w - 9, y + 2, 2, 2, P["amber"], opacity=live))
    return "".join(out)


def clampf(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


# ------------------------------------------------------------------ phase bar

def phase_bar(x, y, w, active, progress, labels=None, opacity=1.0, mode="cycle"):
    """Four-segment stage bar. Rightmost segment is the first phase (RTL).

    mode="cycle": a repeating mechanism cycle. The playhead runs inside the
    active segment and the arrows show stroke direction.
    mode="chain": a one-way chain of stages (battery -> motor -> ...). Passed
    stages stay lit and the playhead walks the whole bar.
    """
    labels = labels or [p["label"] for p in PHASES]
    seg_w = w / 4.0
    h = 9
    out = ['<g opacity="%s">' % K.f(opacity)]
    if mode == "cycle":
        down = {0: True, 1: False, 2: True, 3: False}
        for i in range(4):
            sx = x + w - (i + 0.5) * seg_w
            ay = y - 5
            if down[i]:
                out.append(K.line(sx, ay - 3, sx, ay + 2, P["cream_deep"], 1))
                out.append(poly_tri(sx, ay + 3, 2, 1, P["cream_deep"]))
            else:
                out.append(K.line(sx, ay + 2, sx, ay - 3, P["cream_deep"], 1))
                out.append(poly_tri(sx, ay - 4, 2, -1, P["cream_deep"]))
    else:
        for i in range(3):
            ax = x + w - (i + 1) * seg_w
            out.append(K.poly([(ax - 2, y + 4), (ax + 2, y + 1), (ax + 2, y + 7)],
                              P["steel_500"]))
    # track
    for i in range(4):
        px = x + w - (i + 1) * seg_w
        ph = PHASES[i]
        if mode == "chain":
            lit = i <= active
            done = i < active
        else:
            lit = (i == active)
            done = False
        out.append(K.rect(px, y, seg_w - 2, h, ph["dim"]))
        if lit:
            out.append(K.rect(px, y, seg_w - 2, h, ph["lit"],
                              opacity=0.35 if done else 0.55))
        if done:
            out.append(K.rect(px, y, seg_w - 2, h, ph["lit"], opacity=0.45))
        if i == active:
            out.append(K.rect(px, y, (seg_w - 2) * clampf(progress, 0, 1), h, P["white"]))
        out.append(K.rect(px, y, seg_w - 2, h, "none", P["ink_950"], 1, 0.85))
    # labels
    s = TYPE["phase"]
    for i in range(4):
        cx = x + w - (i + 0.5) * seg_w
        lit = (i <= active) if mode == "chain" else (i == active)
        out.append(K.text(cx, y + h + 13, _esc(labels[i]), s[0], s[1],
                          s[2], P["cream"] if lit else P["cream_deep"], "middle",
                          rtl=True, opacity=1.0 if lit else 0.75))
    # playhead
    phx = x + w - (active + clampf(progress, 0, 1)) * seg_w
    out.append(K.line(phx, y - 9, phx, y + h + 1, P["white"], 1))
    out.append(poly_tri(phx, y - 11, 2, -1, P["white"]))
    out.append('</g>')
    return "".join(out)


def poly_tri(cx, cy, r, dirn, fill):
    if dirn > 0:
        pts = [(cx, cy + r), (cx - r, cy - r + 1), (cx + r, cy - r + 1)]
    else:
        pts = [(cx, cy - r), (cx - r, cy + r - 1), (cx + r, cy + r - 1)]
    return K.poly(pts, fill)


# ------------------------------------------------------------------ firing row

def firing_row(x, y, order, banks, active_idx, opacity=1.0):
    """The firing-order strip: 8 bitmap digits, bank-colour squares beneath,
    the currently firing cylinder boxed."""
    n = len(order)
    cell = 24
    total = n * cell
    x0 = (LOGICAL_W - total) / 2.0
    out = ['<g opacity="%s">' % K.f(opacity)]
    for i, num in enumerate(order):
        cx = x0 + i * cell + cell / 2.0
        on = (i == active_idx)
        if on:
            out.append(K.rect(cx - 9, y - 2, 18, 16, P["teal"]))
            out.append(K.rect(cx - 9, y - 2, 18, 16, "none", P["white"], 1, 0.55))
        col = P["ink_950"] if on else P["cream"]
        out.append(bf.draw(str(num), cx, y + 1, 2.0, col, "middle"))
        # bank square
        bc = P["amber"] if banks[i] == "R" else P["teal"]
        out.append(K.rect(cx - 2, y + 16, 4, 4, bc, P["ink_950"], 1))
    out.append('</g>')
    return "".join(out)


# ------------------------------------------------------------------ callouts

def callout(anchor, label_xy, label, opacity=1.0, draw=1.0, side="left"):
    """Leader line from a label to the part it names, with a 1px elbow and a
    small terminal square, exactly like the reference's annotations."""
    if opacity <= 0.001:
        return ""
    ax, ay = anchor
    lx, ly = label_xy
    elbow_x = lx + (10 if side == "left" else -10)
    pts = [(elbow_x, ly - 4), (lx + (26 if side == "left" else -26), ly - 4), (ax, ay)]
    out = ['<g opacity="%s">' % K.f(opacity)]
    # path drawn progressively
    out.append(K.line(pts[0][0], pts[0][1], pts[1][0], pts[1][1], OUT_HALO, 2.5))
    out.append(K.line(pts[0][0], pts[0][1], pts[1][0], pts[1][1], P["cream"], 1))
    if draw > 0.05:
        ex, ey = pts[1]
        dx, dy = ax - ex, ay - ey
        out.append(K.line(ex, ey, ex + dx * draw, ey + dy * draw, OUT_HALO, 2.5))
        out.append(K.line(ex, ey, ex + dx * draw, ey + dy * draw, P["cream"], 1))
        if draw > 0.95:
            out.append(K.rect(ax - 2.5, ay - 2.5, 5, 5, P["amber"], P["ink_950"], 1))
    s = TYPE["callout"]
    out.append('<g paint-order="stroke" stroke="%s" stroke-width="2.4" '
               'stroke-linejoin="round">' % P["ink_950"])
    out.append(K.text(lx, ly - 3, _esc(label), s[0], s[1], s[2], P["cream"],
                      "end" if side == "left" else "start", rtl=True))
    out.append('</g>')
    out.append('</g>')
    return "".join(out)


# ------------------------------------------------------------------ title card

def title_card(lines, cy, t, size=None, opacity_scale=1.0):
    """The end card: heavy Arabic, cream fill, rust outline, hard drop shadow."""
    size = size or TYPE["title"][1]
    lh = TYPE["title"][4]
    out = []
    n = len(lines)
    y0 = cy - (n - 1) * lh / 2.0
    for i, ln in enumerate(lines):
        sc = 1.0 + 0.06 * (1.0 - t)
        out.append(
            '<g transform="translate(%s,%s) scale(%s) translate(%s,%s)" opacity="%s">'
            % (K.f(LOGICAL_W / 2.0), K.f(y0 + i * lh), K.f(sc),
               K.f(-LOGICAL_W / 2.0), K.f(-(y0 + i * lh)), K.f(t * opacity_scale)))
        # shadow
        out.append(K.text(LOGICAL_W / 2.0 + 2, y0 + i * lh + 2, _esc(ln),
                          TYPE["title"][0], size, 800, P["ink_950"], "middle", rtl=True))
        # outline pass
        out.append('<g stroke="%s" stroke-width="3" stroke-linejoin="round" fill="%s" '
                   'paint-order="stroke">' % (P["rust"], P["cream"]))
        out.append(K.text(LOGICAL_W / 2.0, y0 + i * lh, _esc(ln),
                          TYPE["title"][0], size, 800, P["cream"], "middle", rtl=True))
        out.append('</g>')
        out.append('</g>')
    return "".join(out)


# ------------------------------------------------------------------ slow-mo

def slowmo_chip(x, y, factor, opacity=1.0):
    """Left-edge bracket + ×1/N, the way the reference marks its time dilation."""
    out = ['<g opacity="%s">' % K.f(opacity)]
    out.append(K.line(x, y - 7, x, y + 7, P["cream_deep"], 1))
    out.append(K.line(x, y - 7, x + 5, y - 7, P["cream_deep"], 1))
    out.append(K.line(x, y + 7, x + 5, y + 7, P["cream_deep"], 1))
    txt = "x1/%d" % factor if factor > 1 else "x1"
    out.append(bf.draw(txt, x + 8, y - 5, 1.4, P["cream_dim"]))
    out.append('</g>')
    return "".join(out)


# ------------------------------------------------------------------ gauge

def angle_gauge(x, y, w, value, lo, hi, label="ANGLE"):
    """Bipolar readout for a part that rocks instead of rotating: a ticked
    track, a fill from the centre, a needle block and the live value."""
    tx0, tx1 = x + 78.0, x + w - 30.0
    ty = y + 9.0
    out = [K.text(x, y + 12, _esc(label), TYPE["hud_label"][0], TYPE["hud_label"][1],
                  TYPE["hud_label"][2], P["steel_200"], "start",
                  ls=TYPE["hud_label"][3])]
    out.append(K.line(tx0, ty, tx1, ty, P["steel_600"], 1))
    for i in range(-4, 5):
        px = tx0 + (i + 4) / 8.0 * (tx1 - tx0)
        tall = 4 if i == 0 else 2
        out.append(K.line(px, ty - tall, px, ty + tall,
                          P["cream_deep"] if i == 0 else P["steel_400"], 1))
    cxm = (tx0 + tx1) / 2.0
    u = (value - lo) / float(hi - lo) if hi > lo else 0.5
    px = tx0 + clampf(u, 0.0, 1.0) * (tx1 - tx0)
    out.append(K.rect(min(cxm, px), ty - 2, abs(px - cxm), 4, P["amber"], opacity=0.45))
    out.append(K.rect(px - 2.5, ty - 2.5, 5, 5, P["amber"], P["ink_950"], 1))
    out.append(K.rect(px - 1, ty - 1, 2, 2, P["white"]))
    out.append(bf.draw("%+d" % int(round(value)), x + w, y + 1, 1.8, P["amber"], "end"))

    return "".join(out)


# ------------------------------------------------------------------ steps

def step_gauge(x, y, w, active, n, labels=None, opacity=1.0):
    """Progress strip for a diagram: one cell per stage, the current stage
    filled, its Arabic name underneath."""
    labels = labels or []
    n = max(1, int(n))
    gap = 3.0
    cell = (w - gap * (n - 1)) / float(n)
    o = ['<g opacity="%s">' % K.f(opacity)]
    for i in range(n):
        cx = x + i * (cell + gap)
        tone = P["amber"] if i == active else P["steel_600"]
        o.append(K.rect(cx, y + 4, cell, 7, P["ink_800"]))
        if i < active:
            o.append(K.rect(cx, y + 4, cell, 7, P["steel_400"], opacity=0.8))
        elif i == active:
            o.append(K.rect(cx, y + 4, cell, 7, tone, opacity=0.55))
            o.append(K.rect(cx, y + 4, cell, 7, "none", P["cream"], 1, 0.7))
        o.append(K.rect(cx, y + 4, cell, 7, "none", P["ink_950"], 1, 0.9))
        o.append(bf.draw(str(i + 1), cx + cell / 2.0, y - 3, 1.0,
                         P["cream"] if i == active else P["steel_400"], "middle"))
    if labels:
        o.append(K.text(x, y + 22, "STEP %d/%d" % (active + 1, n),
                        TYPE["hud_label"][0], TYPE["hud_label"][1],
                        TYPE["hud_label"][2], P["steel_300"], "start",
                        ls=TYPE["hud_label"][3]))
    o.append('</g>')
    return "".join(o)

def label_box(text, rect, anchor, opacity=1.0, draw=1.0, side="left",
              accent=None, size=None, tag=None):
    """A framed label beside the part it names, joined to it by a leader.

    `rect` is (x, y, w, h) in screen coordinates and `anchor` is the point on
    the part. Both are supplied by the caller, which gets them from the part's
    measured bounding box, so the box never sits on the part and never needs
    to guess where the part is.
    """
    if opacity <= 0.001:
        return ""
    x, y, w, h = rect
    ax, ay = anchor
    accent = accent or P["lemon"]
    # leader leaves the box edge that faces the part
    if side == "left":
        ex, ey = x + w, y + h / 2.0
    elif side == "right":
        ex, ey = x, y + h / 2.0
    elif side == "above":
        ex, ey = x + w / 2.0, y + h
    else:
        ex, ey = x + w / 2.0, y
    out = ['<g opacity="%s"%s>' % (K.f(opacity),
                                   ' data-label="%s"' % tag if tag is not None else "")]
    out.append(K.line(ex, ey, ax, ay, OUT_HALO, 2.6))
    out.append(K.line(ex, ey, ax, ay, P["cream"], 1))
    # terminal
    out.append(K.rect(ax - 2.5, ay - 2.5, 5, 5, P["amber"], P["ink_950"], 1))
    # box
    out.append(K.rect(x, y, w, h, P["ink_950"], None, 1, opacity=0.82))
    out.append(K.rect(x, y, w, h, "none", accent, 1))
    out.append(K.rect(x + 2, y + 2, w - 4, 1, accent, opacity=0.35))
    s = TYPE["callout"]
    fs = size or s[1]
    out.append('<g paint-order="stroke" stroke="%s" stroke-width="2.2" '
               'stroke-linejoin="round">' % P["ink_950"])
    out.append(K.text(x + w / 2.0, y + h / 2.0 + fs * 0.36, _esc(text),
                      s[0], fs, s[2], P["cream"], "middle", rtl=True))
    out.append('</g>')
    out.append('</g>')
    return "".join(out)


def label_rect(part_box, text_w, side, bounds, gap=7, pad=10, height=16,
               others=(), placed=()):
    """Where a label box goes for a part.

    Candidates are tried in order: the requested side, the opposite side, then
    above and below. A candidate is rejected if it leaves `bounds` (the stage
    window), covers the part, covers any other measured part, or lands on a
    label already placed. Returns ((x, y, w, h), side) or (None, None).
    """
    bx0, by0, bx1, by1 = part_box
    fx0, fy0, fx1, fy1 = bounds
    w = min(text_w + pad, fx1 - fx0)
    h = height
    order = [side] if side in ("left", "right", "above", "below") else []
    order += [s for s in ("left", "right", "above", "below") if s not in order]
    cx = (bx0 + bx1) / 2.0 - w / 2.0
    cy = (by0 + by1) / 2.0 - h / 2.0
    # One rule only: a box never sits on a part, and never on another label.
    # If nothing fits at this size the caller shrinks the type and asks again.
    for s in order:
            if s == "left":
                x, y = bx0 - gap - w, cy
            elif s == "right":
                x, y = bx1 + gap, cy
            elif s == "above":
                x, y = cx, by0 - gap - h
            else:
                x, y = cx, by1 + gap
            if x < fx0 or x + w > fx1 or y < fy0 or y + h > fy1:
                continue
            rect = (round(x, 1), round(y, 1), w, h)
            if boxes_overlap(rect, (bx0, by0, bx1, by1), pad=1):
                continue
            if any(boxes_overlap(rect, o, pad=1) for o in others):
                continue
            if any(boxes_overlap(rect, p, pad=3) for p in placed):
                continue
            return rect, s
    return None, None


def label_rect_search(part_box, text_w, bounds, others=(), placed=(), pad=8,
                      height=14, step=6):
    """Last resort before dropping a label: the nearest empty patch of the
    stage window, anywhere, with a longer leader. Still never on a part."""
    bx0, by0, bx1, by1 = part_box
    fx0, fy0, fx1, fy1 = bounds
    w = min(text_w + pad, fx1 - fx0)
    cx = (bx0 + bx1) / 2.0
    cy = (by0 + by1) / 2.0
    best = None
    y = fy0
    while y + height <= fy1:
        x = fx0
        while x + w <= fx1:
            rect = (round(x, 1), round(y, 1), w, height)
            if not boxes_overlap(rect, (bx0, by0, bx1, by1), pad=2) and \
                    not any(boxes_overlap(rect, o, pad=1) for o in others) and \
                    not any(boxes_overlap(rect, p, pad=3) for p in placed):
                mx = rect[0] + w / 2.0
                my = rect[1] + height / 2.0
                d = (mx - cx) ** 2 + (my - cy) ** 2
                if best is None or d < best[0]:
                    side = ("left" if mx < bx0 else
                            "right" if mx > bx1 else
                            "above" if my < by0 else "below")
                    best = (d, rect, side)
            x += step
        y += step
    return (best[1], best[2]) if best else (None, None)


def boxes_overlap(a, b, pad=3):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (ax + aw + pad <= bx or bx + bw + pad <= ax or
                ay + ah + pad <= by or by + bh + pad <= ay)
