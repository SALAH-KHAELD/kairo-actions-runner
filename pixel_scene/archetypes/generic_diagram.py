"""Archetype: generic diagram (the catch-all).

For a topic with no dedicated machine. The model supplies the objects, the
arrangement and the flow; this draws them in the same design system as the
engine: chamfered plates, 2px outlines, dithered depth, a live pulse walking
the path, a HUD and a stage bar that follows it.

It is deliberately a diagram, not a slide: every plate is drawn, shadowed and
indexed, the path is a real polyline with elbows and arrowheads, and the pulse
is the thing the HUD and the stage bar are reading.
"""

import math

from design_system import PALETTE as P, LAYOUT
import bitmap_font as bf
import components as C
import svgkit as K

OUT = P["ink_950"]

DITHER_COLORS = {
    "teal": P["teal"], "cream": P["cream"], "amber": P["amber"],
    "rust": P["rust"], "steel": P["steel_400"], "brass": P["brass"],
    "ink": P["ink_950"], "white": P["white"], "amber_hi": P["amber_hi"],
    "steel_dk": P["steel_700"], "steel_lt": P["steel_300"],
    "cream_dim": P["cream_dim"],
}

TONES = {"amber": P["amber"], "teal": P["teal"], "cream": P["cream"],
         "rust": P["rust"], "brass": P["brass"], "steel": P["steel_300"]}

NODE_W, NODE_H = 74, 40
GAP = 16


def _pts(seq):
    return [(round(x, 2), round(y, 2)) for x, y in seq]


class Diagram:
    """Positions, path and pulse. One angle drives everything, like the engine."""

    def __init__(self, nodes, layout="chain", pass_seconds=2.6, seed=1):
        self.nodes = list(nodes)[:5]
        self.layout = layout if layout in ("chain", "cycle", "column") else "chain"
        self.pass_seconds = max(0.6, float(pass_seconds))
        self.rpm = 60.0 / self.pass_seconds       # one path pass per revolution
        self.seed = seed
        self._theta = 0.0
        self.u = 0.0
        self.step = 0
        self._place()

    # -- layout -----------------------------------------------------------
    def _place(self):
        n = len(self.nodes)
        pts = []
        if self.layout == "chain":
            if n <= 3:
                gap = 22.0 if n == 3 else GAP
                total = n * NODE_W + (n - 1) * gap
                x = LAYOUT["hud_x"] + (LAYOUT["hud_w"] - total) / 2.0
                for i in range(n):
                    pts.append((x + i * (NODE_W + gap) + NODE_W / 2.0, 330.0))
            elif n == 4:                       # serpentine: two rows, reading order
                for xx, yy in ((128, 272), (240, 272), (240, 364), (128, 364)):
                    pts.append((float(xx), float(yy)))
            else:                              # three over two
                total = 3 * NODE_W + 2 * 14.0
                x = LAYOUT["hud_x"] + (LAYOUT["hud_w"] - total) / 2.0
                for i in range(3):
                    pts.append((x + i * (NODE_W + 14.0) + NODE_W / 2.0, 274.0))
                for i in range(n - 3):
                    pts.append((x + (1.5 - i) * (NODE_W + 14.0) + NODE_W / 2.0, 386.0))
        elif self.layout == "column":
            y0 = 330.0 - ((n - 1) * 56.0) / 2.0
            for i in range(n):
                pts.append((180.0, y0 + i * 56.0))
        else:                                      # cycle
            rx, ry = 96.0, 74.0
            for i in range(n):
                a = -math.pi / 2.0 + 2.0 * math.pi * i / n
                pts.append((180.0 + rx * math.cos(a), 330.0 + ry * math.sin(a)))
        self.centres = pts
        self.path = self._build_path(pts)
        self.cum = [0.0]
        for i in range(1, len(self.path)):
            dx = self.path[i][0] - self.path[i - 1][0]
            dy = self.path[i][1] - self.path[i - 1][1]
            self.cum.append(self.cum[-1] + math.hypot(dx, dy))
        self.length = self.cum[-1] or 1.0

    def _build_path(self, pts):
        """Orthogonal elbows between node centres, exiting and entering the
        plates on the side that faces the next node."""
        path = []
        n = len(pts)
        for i in range(n):
            ax, ay = pts[i]
            if self.layout == "cycle" and i == n - 1:
                bx, by = pts[0]
            elif i == n - 1:
                break
            else:
                bx, by = pts[i + 1]
            dx, dy = bx - ax, by - ay
            if abs(dx) >= abs(dy):
                sx = NODE_W / 2.0 if dx > 0 else -NODE_W / 2.0
                ex = -NODE_W / 2.0 if dx > 0 else NODE_W / 2.0
                path.append((ax + sx, ay))
                path.append((ax + sx + (12 if dx > 0 else -12), ay))
                path.append((bx + ex - (12 if dx > 0 else -12), by))
                path.append((bx + ex, by))
            else:
                sy = NODE_H / 2.0 if dy > 0 else -NODE_H / 2.0
                ey = -NODE_H / 2.0 if dy > 0 else NODE_H / 2.0
                path.append((ax, ay + sy))
                path.append((ax, ay + sy + (12 if dy > 0 else -12)))
                path.append((bx, by + ey - (12 if dy > 0 else -12)))
                path.append((bx, by + ey))
        if self.layout == "cycle" and path:
            path.append(path[0])
        return path

    # -- clock ------------------------------------------------------------
    def set_theta(self, theta_deg):
        self._theta = theta_deg

    def cycle(self, theta_deg):
        self._theta = theta_deg
        self.u = (theta_deg % 360.0) / 360.0
        # which node the pulse is nearest to
        px, py = self.point_at(self.u)
        best, bd = 0, 1e9
        for i, (cx, cy) in enumerate(self.centres):
            d = (cx - px) ** 2 + (cy - py) ** 2
            if d < bd:
                best, bd = i, d
        self.step = best
        self.pulse = (px, py)
        return self

    def point_at(self, u):
        if not self.path:
            return (180.0, 330.0)
        d = max(0.0, min(1.0, u)) * self.length
        for i in range(1, len(self.cum)):
            if self.cum[i] >= d:
                seg = self.cum[i] - self.cum[i - 1] or 1.0
                t = (d - self.cum[i - 1]) / seg
                a, b = self.path[i - 1], self.path[i]
                return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        return self.path[-1]

    # -- queries ----------------------------------------------------------
    def metric(self, name):
        n = max(1, len(self.nodes))
        if name == "nodes":
            return n
        if name == "step":
            return self.step + 1
        if name == "flow":
            return "%.1f" % (n / self.pass_seconds)
        if name == "pass":
            return "%.1f" % self.pass_seconds
        return None

    def graph_traces(self, w, h):
        """Two traces: the pulse's position (a staircase, one step per node)
        and the path position itself, which is what is actually moving."""
        mid, amp = h / 2.0, (h - 8.0) / 2.0
        n = max(1, len(self.nodes))
        steps = []
        for i in range(49):
            x = w * i / 48.0
            u = (self.u + (1.0 - i / 48.0) * 0.5) % 1.0
            k = min(n - 1, int(u * n))
            steps.append((x, mid - amp * 0.45 + amp * 0.9 * (k / max(n - 1, 1))))
        pts = []
        for i in range(49):
            x = w * i / 48.0
            u = (self.u + (1.0 - i / 48.0) * 0.5) % 1.0
            pts.append((x, mid + amp * 0.7 - amp * 1.4 * u))
        return [(steps, P["amber"]), (pts, P["teal"])]


ANCHORS = {"stage_centre": [180, 330]}
STAGE_BOX = (40, 215, 320, 470)


class GenericDiagram:
    ANCHORS = ANCHORS
    STAGE_BOX = STAGE_BOX
    name = "generic_diagram"

    def __init__(self, spec):
        self.spec = spec
        m = spec["machine"]
        self.engine = Diagram(m.get("nodes") or [],
                              m.get("layout", "chain"),
                              m.get("pass_seconds", 2.6),
                              int(spec.get("seed", 1)))
        self.seed = int(spec.get("seed", 1))
        self.duration = float(spec["duration"])

    # ------------------------------------------------------------- hooks
    def motor_rpm(self):
        return self.engine.rpm

    def defs(self):
        return (K.dither_defs(DITHER_COLORS)
                + K.dot_grid_defs([("dot", P["ink_500"], 4),
                                   ("peg", P["steel_800"], 6),
                                   ("fine", P["ink_700"], 2)])
                + K.vignette_defs())

    def row_svg(self, y):
        e = self.engine
        n = max(1, len(e.nodes))
        return C.step_gauge(LAYOUT["hud_x"], y, LAYOUT["hud_w"], e.step, n,
                            [n_.get("label", "") for n_ in e.nodes])

    def phase_state(self, t):
        """The stage bar walks the same path the pulse does."""
        e = self.engine
        n = max(1, len(e.nodes))
        pos = e.u * n
        return min(3, int(pos * 4.0 / n)), (pos * 4.0 / n) % 1.0, "chain"

    # ------------------------------------------------------------- draw
    def _backdrop(self):
        o = [K.rect(26, 192, 308, 258, P["ink_850"]),
             K.rect(26, 192, 308, 258, "none", P["ink_600"], 1),
             K.rect(28, 194, 304, 254, "url(#grid-peg)", opacity=0.5)]
        for cx, cy, dx, dy in ((26, 192, 1, 1), (334, 192, -1, 1),
                               (26, 450, 1, -1), (334, 450, -1, -1)):
            o.append(K.line(cx, cy, cx + dx * 8, cy, P["steel_600"], 1, 0.8))
            o.append(K.line(cx, cy, cx, cy + dy * 8, P["steel_600"], 1, 0.8))
        return "".join(o)

    def _links(self):
        e = self.engine
        o = []
        if len(e.path) > 1:
            o.append(K.pline(e.path, OUT, 4, 0.9))
            o.append(K.pline(e.path, P["steel_500"], 2))
            # arrowheads at each node entry
            for i in range(1, len(e.path)):
                a, b = e.path[i - 1], e.path[i]
                if (i + 1) % 4 != 0:
                    continue
                dx, dy = b[0] - a[0], b[1] - a[1]
                L = math.hypot(dx, dy) or 1.0
                ux, uy = dx / L, dy / L
                tipx, tipy = b[0] - ux * 2, b[1] - uy * 2
                px, py = -uy, ux
                o.append(K.poly(_pts([(tipx, tipy),
                                      (tipx - ux * 6 + px * 3.5, tipy - uy * 6 + py * 3.5),
                                      (tipx - ux * 6 - px * 3.5, tipy - uy * 6 - py * 3.5)]),
                                P["steel_300"], OUT, 1))
        return "".join(o)

    def _node(self, i, cx, cy, label, tone, active, done):
        x, y = cx - NODE_W / 2.0, cy - NODE_H / 2.0
        col = TONES.get(tone, P["amber"])
        o = []
        # cast shadow
        o.append(K.poly(_pts([(x + 3, y + 4), (x + NODE_W + 3, y + 4),
                              (x + NODE_W + 1, y + NODE_H + 4), (x + 1, y + NODE_H + 4)]),
                        K.dither("ink", 3)))
        body = [(x + 5, y), (x + NODE_W, y), (x + NODE_W, y + NODE_H - 5),
                (x + NODE_W - 5, y + NODE_H), (x, y + NODE_H), (x, y + 5)]
        o.append(K.poly(_pts(body), P["ink_700"], OUT, 2))
        o.append(K.poly(_pts([(x + 5, y), (x + NODE_W, y), (x + NODE_W, y + 4),
                              (x + 5, y + 4)]), col if (active or done) else P["steel_600"]))
        o.append(K.poly(_pts([(x, y + NODE_H - 6), (x + NODE_W, y + NODE_H - 6),
                              (x + NODE_W, y + NODE_H), (x, y + NODE_H)]),
                        K.dither("steel_dk", 2)))
        if active:
            o.append(K.rect(x + 2, y + 6, 2, NODE_H - 10, col))
            o.append(K.rect(x + 4, y + 6, NODE_W - 8, NODE_H - 16,
                            K.dither("amber", 1), opacity=0.2))
        # index
        o.append(bf.draw(str(i + 1), x + 6, y + 7, 1.0,
                         col if active else P["steel_400"]))
        # label
        o.append(K.text(cx + 4, cy + 5, label, "'Alexandria', sans-serif", 10.5, 700,
                        P["cream"] if (active or done) else P["cream_dim"],
                        "middle", rtl=True))
        return "".join(o)

    def _pulse(self):
        e = self.engine
        if not e.path:
            return ""
        o = []
        for k, a in ((0.055, 0.18), (0.035, 0.3), (0.018, 0.45)):
            px, py = e.point_at((e.u - k) % 1.0)
            o.append(K.rect(px - 2, py - 2, 4, 4, P["amber"], opacity=a))
        back = [e.point_at((e.u - 0.02) % 1.0), e.pulse]
        o.append(K.pline(back, P["amber_hi"], 2))
        px, py = e.pulse
        o.append(K.rect(px - 3.5, py - 3.5, 7, 7, P["amber"], OUT, 1))
        o.append(K.rect(px - 1.5, py - 1.5, 3, 3, P["white"]))
        return "".join(o)

    PARTS = ["node_0", "node_1", "node_2", "node_3", "node_4"]

    def part_svg(self, name, theta, t):
        """A single node, so a label can be placed against its real box."""
        e = self.engine
        e.cycle(theta)
        if name.startswith("node_"):
            i = int(name.split("_")[1])
            if i < len(e.nodes):
                cx, cy = e.centres[i]
                node = e.nodes[i]
                active = (i == e.step)
                done = (i < e.step) if e.layout != "cycle" else False
                return self._node(i, cx, cy, node.get("label", ""),
                                  node.get("tone", "amber"), active, done)
            return ""
        return self.machine_svg(theta, t)

    def machine_svg(self, theta, t):
        e = self.engine
        e.cycle(theta)
        parts = [self._backdrop(), self._links()]
        n = max(1, len(e.nodes))
        for i, node in enumerate(e.nodes):
            cx, cy = e.centres[i]
            active = (i == e.step)
            done = (i < e.step) if e.layout != "cycle" else False
            parts.append(self._node(i, cx, cy, node.get("label", ""),
                                    node.get("tone", "amber"), active, done))
        parts.append(self._pulse())
        return '<g id="machine">%s</g>' % "".join(parts)
