"""Archetype: mechanical cutaway.

A machine cross-section drawn in code, with moving parts, phase-coloured
combustion chambers, a live HUD reading, callouts and a title card. The spec
supplies values; every coordinate below is fixed by the design system.

Draw order is what makes it read as an object rather than a diagram:
backdrop -> stand -> crankcase -> rods (hidden behind the block) -> flywheel
-> cast banks -> bores -> valves -> pistons -> pins -> plumbing -> effects.
"""

import math

from design_system import PALETTE as P, LAYOUT, LOGICAL_W, PHASES
import bitmap_font as bf
import components as C
import mechanical as M
import sprites as S
import svgkit as K

DITHER_COLORS = {
    "teal": P["teal"], "cream": P["cream"], "amber": P["amber"],
    "rust": P["rust"], "steel": P["steel_400"], "brass": P["brass"],
    "ink": P["ink_950"], "white": P["white"], "amber_hi": P["amber_hi"],
    "steel_dk": P["steel_700"], "steel_lt": P["steel_300"],
}

OUT = P["ink_950"]


def _pr(bank, d0, d1, w0, w1):
    return [M.at(bank, d0, w0), M.at(bank, d1, w0),
            M.at(bank, d1, w1), M.at(bank, d0, w1)]


ANCHORS = {"piston_left": [122, 320], "piston_right": [238, 320],
           "valve_left": [104, 262], "valve_right": [256, 262],
           "crank": [180, 398], "flywheel": [180, 410],
           "bank_left": [140, 352], "bank_right": [220, 352],
           "crankcase": [180, 372]}
STAGE_BOX = (40, 215, 320, 468)


class MechanicalCutaway:
    ANCHORS = ANCHORS
    STAGE_BOX = STAGE_BOX
    name = "mechanical_cutaway"

    def __init__(self, spec):
        self.spec = spec
        m = spec["machine"]
        self.engine = M.Engine(m["firing_order"], m.get("rpm", 6600))
        self.seed = int(spec.get("seed", 1))
        self.duration = float(spec["duration"])
        # sprite stage: image-model parts, assembled by the same kinematics.
        # Off unless the spec asks for it, and every part degrades to code.
        self.use_sprites = bool(m.get("sprites"))
        # which parts may come from sprites; None means all that exist
        self.sprite_parts = m.get("sprite_parts")
        self._sprite_cache = {}

    def _sprite(self, name):
        """(uri, w, h) or None. Never raises: artwork is optional."""
        if not self.use_sprites:
            return None
        if self.sprite_parts is not None and name not in self.sprite_parts:
            return None
        if name not in self._sprite_cache:
            try:
                self._sprite_cache[name] = S.sprite(name)
            except Exception:
                self._sprite_cache[name] = None
        return self._sprite_cache[name]

    @staticmethod
    def _img(uri, x, y, w, h, extra=""):
        return ('<image x="%.2f" y="%.2f" width="%d" height="%d" href="%s" '
                'style="image-rendering:pixelated"%s/>'
                % (x, y, w, h, uri, extra))

    # --------------------------------------------------------------- hooks
    def motor_rpm(self):
        return self.engine.rpm

    def row_svg(self, y):
        order = self.spec["machine"]["firing_order"]
        banks = ["R" if n % 2 == 1 else "L" for n in order]
        return C.firing_row(0, y, order, banks, self.engine.bang_index())

    def phase_state(self, t):
        c0 = self.engine.cyls[0]
        return int(c0.stroke), (c0.alpha % 180.0) / 180.0, "cycle"

    # ---------------------------------------------------------------- defs
    def defs(self):
        return (K.dither_defs(DITHER_COLORS)
                + K.dot_grid_defs([("dot", P["ink_500"], 4),
                                   ("peg", P["steel_800"], 6),
                                   ("fine", P["ink_700"], 2)])
                + K.vignette_defs())

    # ------------------------------------------------------------ backdrop
    def _backdrop(self):
        o = [K.rect(26, 192, 308, 258, P["ink_850"]),
             K.rect(26, 192, 308, 258, "none", P["ink_600"], 1),
             K.rect(28, 194, 304, 254, "url(#grid-peg)", opacity=0.5),
             K.rect(118, 192, 124, 258, P["ink_800"], opacity=0.5)]
        # floor plate
        o.append(K.rect(26, 434, 308, 16, P["ink_800"]))
        o.append(K.rect(26, 434, 308, 1, P["steel_800"]))
        o.append(K.rect(26, 449, 308, 1, OUT))
        # floor shadow under the machine
        o.append(K.poly([(96, 434), (264, 434), (250, 442), (110, 442)],
                        K.dither("ink", 2)))
        return "".join(o)

    def _stand(self):
        o = []
        o.append(K.poly([(150, 424), (210, 424), (218, 440), (142, 440)], P["steel_700"]))
        o.append(K.poly([(150, 424), (210, 424), (218, 440), (142, 440)], "none", OUT, 2))
        o.append(K.poly([(152, 426), (208, 426), (210, 431), (150, 431)], P["steel_600"]))
        for lx, rx in ((152, 128), (208, 232)):
            o.append(K.poly([(lx, 440), (lx + 9, 440), (rx + 7, 452), (rx, 452)],
                            P["steel_600"], OUT, 2))
            o.append(K.poly([(rx - 2, 450), (rx + 9, 450), (rx + 11, 456), (rx - 4, 456)],
                            P["steel_700"], OUT, 1))
        return "".join(o)

    def _crankcase(self):
        sp = self._sprite("crankcase")
        if sp:
            return self._img(sp[0], 128, 336, sp[1], sp[2])
        o = []
        o.append(K.poly([(140, 336), (220, 336), (232, 402), (128, 402)], P["steel_700"]))
        o.append(K.poly([(140, 336), (220, 336), (232, 402), (128, 402)], "none", OUT, 2))
        o.append(K.poly([(143, 340), (217, 340), (219, 350), (141, 350)], P["steel_600"]))
        o.append(K.poly([(131, 360), (229, 360), (231, 368), (129, 368)], P["steel_600"]))
        o.append(K.poly([(131, 360), (229, 360), (231, 368), (129, 368)], "none", OUT, 1))
        for bx in (146, 214):
            for by in (354, 386):
                o.append(K.circle(bx, by, 1.8, P["steel_400"], OUT, 1))
        # nameplate
        o.append(K.rect(150, 372, 60, 10, P["brass_deep"]))
        o.append(K.rect(150, 372, 60, 10, "none", OUT, 1))
        o.append(K.rect(151, 373, 58, 2, P["brass"], opacity=0.5))
        return "".join(o)

    def _bank(self, bank):
        # code geometry, deliberately: the bank has to register against the
        # bores and the pistons inside it, and a single stretched sprite cannot.
        o = []
        d0, d1 = M.BLOCK_D
        hw = M.BLOCK_W
        # back plate: the casting seen edge-on, offset for depth
        back = _pr(bank, d0 + 4, d1 + 5, -hw + 2, hw + 5)
        o.append(K.poly([(p[0] + 5, p[1] + 5) for p in back], P["steel_800"], OUT, 2))
        o.append(K.poly([(p[0] + 5, p[1] + 5) for p in back], K.dither("ink", 1)))
        # casting
        o.append(K.poly(_pr(bank, d0, d1, -hw, hw), P["steel_600"], OUT, 2))
        # outer face + highlight
        o.append(K.poly(_pr(bank, d0 + 2, d1 - 2, hw - 11, hw), P["steel_500"]))
        o.append(K.poly(_pr(bank, d0 + 2, d1 - 2, hw - 2, hw), P["steel_300"]))
        # inner face shadow
        o.append(K.poly(_pr(bank, d0 + 2, d1 - 2, -hw, -hw + 10), P["steel_600"]))
        o.append(K.poly(_pr(bank, d0 + 2, d1 - 2, -hw, -hw + 3), P["steel_700"]))
        o.append(K.poly(_pr(bank, d0 + 2, d1 - 2, -hw, -hw + 1), OUT, opacity=0.85))
        # dithered shading across the face
        o.append(K.poly(_pr(bank, d0 + 2, d1 - 2, -hw + 9, -hw + 16), K.dither("steel_dk", 2)))
        o.append(K.poly(_pr(bank, d0 + 2, d1 - 2, hw - 16, hw - 11), K.dither("steel_lt", 1)))
        # cooling fins on the outer face
        for i in range(7):
            d = d0 + 10 + i * 18
            if d > d1 - 10:
                break
            a, b = M.at(bank, d, hw - 9), M.at(bank, d, hw - 1)
            o.append(K.line(a[0], a[1], b[0], b[1], OUT, 1, 0.7))
            a, b = M.at(bank, d + 1, hw - 9), M.at(bank, d + 1, hw - 1)
            o.append(K.line(a[0], a[1], b[0], b[1], P["steel_300"], 1, 0.45))
        # seams between the bores
        for i in range(1, 4):
            d = (M.BORE_D[i - 1] + M.BORE_D[i]) / 2.0
            a, b = M.at(bank, d, -hw + 1), M.at(bank, d, hw - 1)
            o.append(K.line(a[0], a[1], b[0], b[1], OUT, 1, 0.9))
        # head plate at the outer end
        o.append(K.poly(_pr(bank, d1 - 8, d1, -hw, hw), P["steel_700"], OUT, 2))
        o.append(K.poly(_pr(bank, d1 - 8, d1 - 5, -hw + 2, hw - 2), P["steel_600"]))
        # bolts
        for d in (d0 + 5, d1 - 4):
            for w in (-hw + 5, hw - 5):
                p = M.at(bank, d, w)
                o.append(K.circle(p[0], p[1], 2.0, P["steel_400"], OUT, 1))
                o.append(K.circle(p[0], p[1], 0.8, P["steel_200"]))
        for i in range(3):
            p = M.at(bank, d0 + 26 + i * 52, hw - 6)
            o.append(K.circle(p[0], p[1], 1.6, P["steel_400"], OUT, 1))
        return "".join(o)

    def _chamber(self, c):
        bank, k = c.bank, c.k
        d = M.BORE_D[k]
        ph = PHASES[c.phase]
        hw, hl = M.BORE_W / 2.0, M.BORE_LEN / 2.0
        o = [K.poly(_pr(bank, d - hl, d + hl, -hw, hw), ph["ink"])]
        # solid deep tone, then a dithered ramp toward the crown
        o.append(K.poly(_pr(bank, d - hl + 1, d + hl - 1, -hw + 1, hw - 1), ph["deep"]))
        o.append(K.poly(_pr(bank, d - hl + 2, d + hl - 1, -hw + 2, hw - 2),
                        K.dither(ph["dither"], 3)))
        o.append(K.poly(_pr(bank, d - hl + 5, d + hl - 1, -hw + 4, hw - 4),
                        K.dither(ph["dither"], 4)))
        o.append(K.poly(_pr(bank, d + 5, d + hl - 1, -hw + 6, hw - 6), ph["lit"],
                        opacity=0.55))
        # lit crown rim
        o.append(K.poly(_pr(bank, d + hl - 2, d + hl - 1, -hw + 3, hw - 3), ph["lit"]))
        # bore wall highlights
        for w in (-hw, hw):
            a, b = M.at(bank, d - hl, w), M.at(bank, d + hl, w)
            o.append(K.line(a[0], a[1], b[0], b[1], P["steel_300"], 1, 0.35))
        o.append(K.poly(_pr(bank, d - hl, d + hl, -hw, hw), "none", OUT, 2))
        return "".join(o)

    def _head(self, c):
        o = []
        bank, k = c.bank, c.k
        d = M.BORE_D[k] + M.BORE_LEN / 2.0
        for w, lift in ((-7, c.intake), (7, c.exhaust)):
            top = M.at(bank, d + 9, w)
            bot = M.at(bank, d - 2 + 3.0 * lift, w)
            o.append(K.line(top[0], top[1], bot[0], bot[1], P["steel_200"], 1))
            # spring coil
            for s_i in range(3):
                p1 = M.at(bank, d + 6 + s_i * 2, w - 2)
                p2 = M.at(bank, d + 6 + s_i * 2, w + 2)
                o.append(K.line(p1[0], p1[1], p2[0], p2[1], P["steel_300"], 1, 0.85))
            # valve head, drawn as a small T
            hv = M.at(bank, bot[0] and d - 3 + 3.0 * lift, w)
            o.append(K.line(M.at(bank, d - 3 + 3.0 * lift, w - 2)[0],
                            M.at(bank, d - 3 + 3.0 * lift, w - 2)[1],
                            M.at(bank, d - 3 + 3.0 * lift, w + 2)[0],
                            M.at(bank, d - 3 + 3.0 * lift, w + 2)[1], P["steel_200"], 2))
        pp = M.at(bank, d + 3, 0)
        o.append(K.circle(pp[0], pp[1], 2.0, P["brass"], OUT, 1))
        o.append(K.circle(pp[0], pp[1], 0.9, P["amber_hi"]))
        return "".join(o)

    def _piston(self, c):
        bank = c.bank
        d = c.piston_d
        hl, hw = M.PISTON_LEN / 2.0, M.PISTON_W / 2.0
        o = [K.poly(_pr(bank, d - hl, d + hl, -hw, hw), P["steel_300"], OUT, 1)]
        o.append(K.poly(_pr(bank, d - hl, d - hl + 4, -hw, hw), P["steel_400"]))
        o.append(K.poly(_pr(bank, d + 2, d + 3, -hw, hw), OUT, opacity=0.9))
        o.append(K.poly(_pr(bank, d - hl, d - hl + 2, -hw, -hw + 5), K.dither("ink", 1)))
        o.append(K.poly(_pr(bank, d - hl, d + hl, -hw, hw), "none", OUT, 1))
        o.append(K.circle(c.pin[0], c.pin[1], 2.2, P["steel_200"], OUT, 1))
        return "".join(o)

    def _rod(self, c):
        a, b = c.pin, c.crank_pin
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / L * 3.0, dx / L * 3.0
        pts = [(a[0] + nx, a[1] + ny), (b[0] + nx * 0.8, b[1] + ny * 0.8),
               (b[0] - nx * 0.8, b[1] - ny * 0.8), (a[0] - nx, a[1] - ny)]
        o = [K.poly(pts, P["steel_500"], OUT, 1)]
        o.append(K.line(a[0], a[1], b[0], b[1], P["steel_300"], 1, 0.4))
        return "".join(o)

    def _crank(self):
        o = []
        cx, cy = M.CRANK
        half = 1.5 * M.JOURNAL_GAP + 6
        o.append(K.rect(cx - half, cy - 4, half * 2, 8, P["steel_500"]))
        o.append(K.rect(cx - half, cy - 4, half * 2, 8, "none", OUT, 1))
        o.append(K.rect(cx - half + 1, cy - 3, half * 2 - 2, 2, P["steel_300"]))
        for j in range(4):
            jx = cx + (j - 1.5) * M.JOURNAL_GAP
            o.append(K.rect(jx - 3, cy - 6, 6, 12, P["steel_600"], OUT, 1))
        return "".join(o)

    def _flywheel(self, theta):
        cx, cy = M.CRANK
        sp = self._sprite("flywheel")
        if sp:
            deg = (theta * 0.5) % 360.0
            return ('<g transform="translate(%.2f,%.2f) rotate(%.2f)">%s</g>'
                    % (cx, cy, deg,
                       self._img(sp[0], -sp[1] / 2.0, -sp[2] / 2.0, sp[1], sp[2])))
        o = [K.circle(cx, cy, M.FLYWHEEL_R, P["steel_600"], OUT, 2)]
        o.append(K.circle(cx, cy, M.FLYWHEEL_R - 1, "none", P["steel_300"], 1, 0.7))
        o.append(K.circle(cx, cy, M.FLYWHEEL_R - 4, K.dither("steel", 2)))
        o.append(K.circle(cx, cy, M.FLYWHEEL_R - 11, P["steel_600"], OUT, 1))
        for i in range(8):
            a = (theta * 0.5 + i * 45.0) * math.pi / 180.0
            x = cx + math.cos(a) * (M.FLYWHEEL_R - 10)
            y = cy + math.sin(a) * (M.FLYWHEEL_R - 10)
            o.append(K.line(cx, cy, x, y, P["steel_500"], 3))
            o.append(K.line(cx, cy, x, y, P["steel_300"], 1, 0.45))
        o.append(K.circle(cx, cy, 7, P["steel_500"], OUT, 1))
        o.append(K.circle(cx, cy, 3, P["brass"], OUT, 1))
        return "".join(o)

    def _pins(self):
        o = []
        for c in self.engine.cyls:
            if c.p < 4:
                x, y = c.crank_pin
                o.append(K.circle(x, y, 3.4, P["steel_400"], OUT, 1))
                o.append(K.circle(x, y, 1.4, P["steel_200"]))
        return "".join(o)

    def _plumbing(self):
        o = []
        for bank in ("L", "R"):
            hw = M.BLOCK_W
            pts = [M.at(bank, M.BLOCK_D[0] + 4, hw - 4), M.at(bank, M.BLOCK_D[1] - 8, hw - 4)]
            o.append(K.pline(pts, OUT, 4))
            o.append(K.pline(pts, P["brass"], 2))
            for i in range(4):
                a = M.at(bank, M.BORE_D[i] + 12, hw - 5)
                b = M.at(bank, M.BORE_D[i] + 12, hw - 16)
                o.append(K.line(a[0], a[1], b[0], b[1], OUT, 3))
                o.append(K.line(a[0], a[1], b[0], b[1], P["brass"], 1))
                o.append(K.circle(b[0], b[1], 1.6, P["brass"], OUT, 1))

        return "".join(o)

    def _brackets(self):
        o = []
        for x0, x1 in ((140, 126), (220, 234)):
            o.append(K.line(x0, 262, x1, 276, OUT, 3))
            o.append(K.line(x0, 262, x1, 276, P["steel_500"], 1))
        # oil lines from the case to each bank
        for sgn in (-1, 1):
            pts = [(180 + sgn * 26, 372), (180 + sgn * 62, 356), (180 + sgn * 92, 330)]
            o.append(K.pline(pts, OUT, 4))
            o.append(K.pline(pts, P["steel_600"], 2))
        return "".join(o)

    def _top_plate(self, theta):
        o = [K.rect(136, 238, 88, 26, P["steel_600"]),
             K.rect(136, 238, 88, 26, "none", OUT, 2),
             K.rect(138, 240, 84, 4, P["steel_500"]),
             K.rect(138, 260, 84, 2, P["steel_700"])]
        for bx in (142, 218):
            for by in (244, 258):
                o.append(K.circle(bx, by, 1.6, P["steel_400"], OUT, 1))
        o.append(K.circle(180, 251, 10, P["ink_950"], P["cream"], 1))
        o.append(K.circle(180, 251, 7, K.dither("cream", 1), opacity=0.3))
        a = (-90 + 55 * math.sin(theta * math.pi / 180.0)) * math.pi / 180.0
        o.append(K.line(180, 251, 180 + math.cos(a) * 8, 251 + math.sin(a) * 8, P["cream"], 1))
        o.append(K.circle(180, 251, 1.3, P["amber"]))
        return "".join(o)

    def _effects(self, t):
        o = []
        for c in self.engine.cyls:
            glow = c.spark if c.spark > 0 else (
                max(0.0, 1.0 - c.alpha / 150.0) * 0.35 if c.phase == 2 else 0.0)
            if glow <= 0.01:
                continue
            bank, k = c.bank, c.k
            centre = M.at(bank, M.BORE_D[k] + 6, 0)
            s = glow
            for lvl, rad in ((1, 20), (2, 14), (3, 9)):
                o.append(K.circle(centre[0], centre[1], rad * (0.65 + 0.5 * s),
                                  K.dither("amber", lvl), opacity=0.5 * s))
            rnd = K.mulberry32(self.seed + c.num * 97 + int(t * 12))
            for i in range(6):
                ang = (i * 60 + rnd() * 34) * math.pi / 180.0
                ln = (4 + rnd() * 10) * s
                o.append(K.line(centre[0] + math.cos(ang) * 2,
                                centre[1] + math.sin(ang) * 2,
                                centre[0] + math.cos(ang) * ln,
                                centre[1] + math.sin(ang) * ln,
                                P["amber_hi"], 1, 0.95 * s))
            o.append(K.circle(centre[0], centre[1], 3.5 * s + 1, P["white"], opacity=s))
        return "".join(o)

    def part_svg(self, name, theta, t):
        """One part on its own, for measurement: the renderer asks the browser
        for this part's real bounding box and places labels against it."""
        e = self.engine
        e.set_theta(theta)
        e.cycle(theta)
        left = [c for c in e.cyls if c.p < 4]
        right = [c for c in e.cyls if c.p >= 4]
        if name == "crank":
            return self._crank()
        if name == "flywheel":
            return self._flywheel(theta)
        if name == "crankcase":
            return self._crankcase()
        if name in ("bank_left", "bank"):
            return self._bank("L")
        if name == "bank_right":
            return self._bank("R")
        if name == "piston_left":
            return "".join(self._piston(c) for c in left)
        if name == "piston_right":
            return "".join(self._piston(c) for c in right)
        if name == "valve_left":
            return "".join(self._head(c) for c in left)
        if name == "valve_right":
            return "".join(self._head(c) for c in right)
        return ""

    def machine_svg(self, theta, t):
        e = self.engine
        e.set_theta(theta)
        e.cycle(theta)
        o = [self._backdrop(), self._stand(), self._crankcase()]
        for c in e.cyls:
            o.append(self._rod(c))
        o.append(self._crank())
        o.append(self._flywheel(theta))
        o.append(self._bank("L"))
        o.append(self._bank("R"))
        for c in e.cyls:
            o.append(self._chamber(c))
        for c in e.cyls:
            o.append(self._head(c))
        for c in e.cyls:
            o.append(self._piston(c))
        o.append(self._pins())
        o.append(self._plumbing())
        o.append(self._top_plate(theta))
        o.append(self._brackets())
        o.append(self._effects(t))
        return "".join(o)
