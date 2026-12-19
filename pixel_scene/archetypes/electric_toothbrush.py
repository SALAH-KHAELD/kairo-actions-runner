"""Archetype: electric toothbrush cutaway.

A brush in section, drawn in code: handle with a cutaway window over the
battery, the board and the motor; the rotor turning inside its housing; the
shaft carrying that rotation up the neck; the head oscillating; bristles that
sweep a real cusp train on an upper molar.

Draw order is what makes it read as an object rather than a diagram:
backdrop -> drive schematic -> gum -> roots -> crown -> plaque -> handle ->
battery -> board -> motor -> neck -> shaft -> head -> bristles -> effects.
"""

import math

from design_system import PALETTE as P, LAYOUT, LOGICAL_W
import bitmap_font as bf
import components as C
import svgkit as K
import sprites as S
import toothbrush as T

OUT = P["ink_950"]

DITHER_COLORS = {
    "teal": P["teal"], "cream": P["cream"], "amber": P["amber"],
    "rust": P["rust"], "steel": P["steel_400"], "brass": P["brass"],
    "ink": P["ink_950"], "white": P["white"], "amber_hi": P["amber_hi"],
    "steel_dk": P["steel_700"], "steel_lt": P["steel_300"],
    "cream_dim": P["cream_dim"],
}


def _pts(seq):
    return [(round(x, 2), round(y, 2)) for x, y in seq]


ANCHORS = {"battery": [70, 372], "board": [110, 384], "motor": [152, 384],
           "shaft": [212, 372], "neck": [222, 366], "head": [285, 366],
           "bristles": [285, 340], "tooth": [300, 296], "gum": [300, 236],
           "handle": [110, 372]}
STAGE_BOX = (30, 215, 345, 470)


class ElectricToothbrush:
    ANCHORS = ANCHORS
    STAGE_BOX = STAGE_BOX
    name = "electric_toothbrush"

    def __init__(self, spec):
        self.spec = spec
        m = spec["machine"]
        self.engine = T.Drive(
            m.get("strokes_per_sec", 292.0),
            m.get("amplitude_deg", 28.0),
            m.get("pressure_n", 1.6),
            m.get("battery_pct", 82),
            seed=int(spec.get("seed", 1)),
        )
        self.seed = int(spec.get("seed", 1))
        self.duration = float(spec["duration"])
        # sprite stage: the tooth is one big organic mass, which is the one
        # thing code geometry draws badly. Off unless the spec asks for it.
        self.use_sprites = bool(m.get("sprites"))
        self.sprite_parts = m.get("sprite_parts")
        self._sprite_cache = {}
        self._prof = None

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
    def _img(uri, x, y, w, h):
        return ('<image x="%.2f" y="%.2f" width="%d" height="%d" href="%s" '
                'style="image-rendering:pixelated"/>' % (x, y, w, h, uri))

    def _profile(self):
        """The occlusal surface, read off the sprite's own pixels: for every
        column, its bottom-most opaque pixel. The bristles meet that, not a
        curve we assumed. Columns where the art has no body yet (the gum
        lobes at the edges) take the deepest value so nothing spikes."""
        if self._prof is None:
            pr = None
            if self._sprite("tooth"):
                try:
                    pr = S.profile("tooth")
                except Exception:
                    pr = None
            if pr:
                raw = list(pr)
                body = [v for v in raw if v > 60]
                if body:
                    deep = max(body)
                    pr = [v if v > 60 else deep for v in raw]
                    self._crown_span = (raw.index(body[0]), len(raw) - 1 - raw[::-1].index(body[-1]))
            self._prof = pr
        return self._prof

    def surf(self, x):
        pr = self._profile()
        if not pr:
            return T.crown_bottom(x)
        t = T.TOOTH
        col = int(round(x - t["x0"]))
        col = 0 if col < 0 else (len(pr) - 1 if col >= len(pr) else col)
        return t["gum_top"] + pr[col]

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
        return C.angle_gauge(LAYOUT["hud_x"], y, LAYOUT["hud_w"], e.angle,
                             -e.amplitude, e.amplitude, "HEAD ANGLE")

    def phase_state(self, t):
        """The drive is a chain, not a repeating cycle: battery -> motor ->
        shaft -> head. The bar walks it as the narration does."""
        caps = (self.spec.get("header") or {}).get("captions") or []
        if len(caps) >= 4:
            for i, c in enumerate(caps[:4]):
                if c["start"] <= t < c["end"]:
                    return i, (t - c["start"]) / max(c["end"] - c["start"], 0.01), "chain"
            if t >= caps[3]["end"]:
                return 3, 1.0, "chain"
            return 0, 0.0, "chain"
        g = 4.0 * (t / max(self.duration, 0.001))
        a = max(0, min(3, int(g)))
        return a, max(0.0, min(1.0, g - a)), "chain"

    # ---------------------------------------------------------- backdrop
    def _backdrop(self):
        o = [K.rect(26, 192, 308, 258, P["ink_850"]),
             K.rect(26, 192, 308, 258, "none", P["ink_600"], 1),
             K.rect(28, 194, 304, 254, "url(#grid-peg)", opacity=0.5)]
        # shelf the brush rests on
        o.append(K.rect(26, 428, 308, 1, P["steel_800"]))
        o.append(K.poly([(40, 416), (184, 416), (196, 424), (30, 424)],
                        K.dither("ink", 2)))
        return "".join(o)

    # ------------------------------------------------- drive schematic
    def _panel(self):
        """Rotation -> oscillation, small: the eccentric pin and the yoke."""
        e = self.engine
        x, y, w, h = T.PANEL["x"], T.PANEL["y"], T.PANEL["w"], T.PANEL["h"]
        cx, cy, r = x + 34, y + 46, 22
        o = [K.rect(x, y, w, h, P["ink_800"]),
             K.rect(x, y, w, h, "none", P["steel_500"], 1),
             K.rect(x + 1, y + 1, w - 2, h - 2, "none", P["ink_950"], 1),
             K.rect(x + 3, y + 3, w - 6, h - 6, "url(#grid-fine)", opacity=0.55)]
        # stator
        o.append(K.circle(cx, cy, r, P["steel_700"], OUT, 2))
        o.append(K.circle(cx, cy, r - 3, "none", P["steel_500"], 1))
        for sx in (-1, 1):
            o.append(K.rect(cx + sx * (r - 4) - 2, cy - 8, 4, 16,
                            K.dither("amber", 2)))
        # rotor core + armature
        o.append(K.circle(cx, cy, 8, P["steel_300"], OUT, 1))
        ax = math.cos(e._theta * T.DEG) * 7.0
        ay = math.sin(e._theta * T.DEG) * 7.0
        o.append(K.line(cx - ax, cy - ay, cx + ax, cy + ay, P["cream_dim"], 2))
        # eccentric pin
        px = cx + e.pin[0] * (r - 7)
        py = cy + e.pin[1] * (r - 7)
        o.append(K.circle(cx, cy, r - 7, "none", P["steel_600"], 1, 0.8, ))
        o.append(K.rect(px - 2, py - 2, 4, 4, P["amber"], OUT, 1))
        # yoke block sliding on the pin
        slide = e.osc * 6.0
        yx = x + 66
        o.append(K.rect(yx, cy - 13 + slide, 13, 26, P["steel_500"], OUT, 1))
        o.append(K.rect(yx + 3, cy - 4 + slide, 7, 8, P["ink_950"]))
        o.append(K.line(yx + 6.5, cy - 4 + slide, yx + 6.5, cy + 4 + slide,
                        P["steel_300"], 1))
        # output rod
        o.append(K.pline([(yx + 13, cy + slide), (x + w - 12, cy + slide * 0.6)],
                         P["brass"], 3))
        o.append(K.pline([(yx + 13, cy + slide), (x + w - 12, cy + slide * 0.6)],
                         OUT, 1))
        # swing arrow
        o.append(K.line(x + w - 26, cy + 18, x + w - 10, cy + 18, P["cream_deep"], 1))
        o.append(K.poly([(x + w - 10, cy + 18), (x + w - 15, cy + 15),
                         (x + w - 15, cy + 21)], P["cream_deep"]))
        o.append(K.poly([(x + w - 26, cy + 18), (x + w - 21, cy + 15),
                         (x + w - 21, cy + 21)], P["cream_deep"]))
        return "".join(o)

    # -------------------------------------------------------------- tooth
    def _tooth(self):
        sp = self._sprite("tooth")
        if not sp:
            return ""
        t = T.TOOTH
        return self._img(sp[0], t["x0"], t["gum_top"], sp[1], sp[2])

    def _gum(self):
        t = T.TOOTH
        w = t["x1"] - t["x0"]
        n = int(w / 4) + 1
        pts = [(t["x0"] + i * 4, t["gum_bot"] + 3.0 * math.sin(i * 0.55))
               for i in range(n)]
        body = [(t["x0"], t["gum_top"]), (t["x1"], t["gum_top"])] + list(reversed(pts))
        o = [K.poly(_pts(body), P["rust_deep"])]
        o.append(K.poly(_pts(body), "none", P["rust"], 1))
        o.append(K.rect(t["x0"], t["gum_top"], w, 2, P["rust"]))
        o.append(K.rect(t["x0"], t["gum_top"] + 2, w, 6, K.dither("rust", 1)))
        o.append(K.rect(t["x0"], t["gum_top"] + 8, w, 6, K.dither("rust", 2)))
        o.append(K.pline(pts, OUT, 1))
        o.append(K.rect(t["x0"], t["gum_top"] + 14, w, 2, P["rust"], opacity=0.5))
        return "".join(o)

    def _roots(self):
        o = []
        for quad in ([(258, 292), (251, 250), (259, 243), (268, 248), (272, 290)],
                     [(298, 290), (300, 248), (309, 243), (317, 250), (312, 292)]):
            o.append(K.poly(_pts(quad), P["cream_dim"], OUT, 2))
            o.append(K.poly(_pts([(quad[1][0] + 2, quad[1][1] + 3),
                                  (quad[2][0], quad[2][1] + 2),
                                  (quad[2][0] + 4, quad[2][1] + 6),
                                  (quad[1][0] + 5, quad[1][1] + 10)]),
                            P["cream"], opacity=0.35))
        return "".join(o)

    def _crown(self):
        t = T.TOOTH
        xs = [t["x0"] + i * 2.0 for i in range(int((t["x1"] - t["x0"]) / 2) + 1)]
        top = t["crown_top"]
        body = [(t["x0"] + 7, top), (t["x1"] - 7, top), (t["x1"] - 1, top + 6),
                (t["x1"], top + 14)]
        body += [(x, T.crown_bottom(x)) for x in reversed(xs)]
        body += [(t["x0"], top + 14), (t["x0"] + 1, top + 6)]
        o = [K.poly(_pts(body), P["white"], OUT, 2)]
        inset = 5.0
        inner = [(t["x0"] + 9, top + inset), (t["x1"] - 9, top + inset),
                 (t["x1"] - 3, top + 15)]
        inner += [(x, T.crown_bottom(x) - inset) for x in reversed(xs[4:-4])]
        inner += [(t["x0"] + 3, top + 15)]
        o.append(K.poly(_pts(inner), P["cream_dim"]))
        o.append(K.poly(_pts(inner), "none", P["cream_deep"], 1, 0.6))
        o.append(K.poly(_pts([(t["x0"] + 9, top + inset), (t["x0"] + 18, top + inset),
                            (t["x0"] + 16, T.crown_bottom(t["x0"] + 16) - inset),
                            (t["x0"] + 5, T.crown_bottom(t["x0"] + 5) - inset)]),
                        K.dither("cream_dim", 2)))
        o.append(K.rect(290, top + 13, 20, 7, P["rust"]))
        o.append(K.rect(290, top + 13, 20, 7, "none", P["rust_deep"], 1))
        o.append(K.rect(292, top + 14, 14, 2, P["amber"], opacity=0.45))
        o.append(K.line(t["x0"] + 10, top + 3, t["x1"] - 12, top + 3,
                        P["white"], 1, 1.0))
        o.append(K.line(t["x0"] + 3, top + 8, t["x0"] + 3, top + 22,
                        P["white"], 1, 0.55))
        return "".join(o)

    def _plaque(self, t):
        """A film on the occlusal surface that the bristles actually clear."""
        clean = K.smoothstep(K.clamp((t - 1.4) / 4.6))
        rnd = K.mulberry32(self.seed * 977 + 5)
        o = []
        for k in range(22):
            fx = T.TOOTH["x0"] + 3 + k * 4.0
            fy = self.surf(fx) + 1.2
            keep = rnd()
            if keep > 1.0 - clean:
                continue
            wpx = 2 if keep < 0.55 else 3
            o.append(K.rect(fx, fy, wpx, 1, P["cream"]))
            o.append(K.rect(fx, fy + 1, wpx - 1, 1, P["amber"], opacity=0.55))
        return "".join(o)

    # ------------------------------------------------------------- handle
    def _handle(self):
        o = []
        body = [(38, 352), (180, 352), (186, 360), (186, 406), (180, 414),
                (38, 414), (32, 406), (32, 360)]
        o.append(K.poly(_pts(body), P["steel_600"], OUT, 2))
        o.append(K.poly(_pts([(38, 353), (180, 353), (184, 359), (38, 359)]),
                        P["steel_500"]))
        o.append(K.poly(_pts([(34, 404), (186, 404), (181, 412), (38, 412)]),
                        K.dither("steel_dk", 2)))
        # grip chevrons
        for i in range(5):
            gx = 36 + i * 5
            o.append(K.line(gx, 366, gx + 3, 370, P["steel_400"], 1, 0.9))
            o.append(K.line(gx, 396, gx + 3, 400, P["steel_400"], 1, 0.9))
        # cutaway window
        o.append(K.rect(44, 358, 132, 50, P["ink_800"]))
        o.append(K.rect(44, 358, 132, 50, "none", OUT, 1))
        o.append(K.rect(45, 359, 130, 2, P["ink_950"]))
        return "".join(o)

    def _battery(self):
        h = T.HANDLE
        y0 = h["y0"] + 9
        o = []
        for i in range(2):
            cy = y0 + i * 23
            o.append(K.rect(48, cy, 44, 21, P["steel_600"], OUT, 1))
            o.append(K.rect(49, cy + 1, 42, 19, P["steel_300"]))
            o.append(K.rect(49, cy + 1, 12, 19, P["brass"]))
            o.append(K.rect(49, cy + 1, 42, 3, P["white"], opacity=0.35))
            o.append(K.rect(61, cy + 1, 2, 19, P["ink_950"]))
            o.append(K.rect(84, cy + 4, 7, 13, P["brass_deep"], OUT, 1))
            o.append(K.rect(86, cy + 2, 3, 17, P["steel_400"]))
            for k in range(3):
                o.append(K.line(68 + k * 4, cy + 5, 68 + k * 4, cy + 16,
                                P["steel_500"], 1, 0.8))
        o.append(K.rect(48, y0 + 48, 44, 2, P["ink_950"]))
        o.append(K.rect(48, y0 + 48, 44 * self.engine.battery / 100.0, 2, P["teal"]))
        return "".join(o)

    def _board(self):
        o = [K.rect(98, 362, 28, 44, P["steel_700"], OUT, 1),
             K.rect(99, 363, 26, 42, K.dither("steel_dk", 2))]
        for ty in (368, 374, 398):
            o.append(K.line(100, ty, 124, ty, P["amber"], 1, 0.7))
        o.append(K.rect(103, 378, 13, 9, P["ink_950"], OUT, 1))
        for i in range(3):
            o.append(K.rect(104 + i * 4, 387, 2, 2, P["amber"]))
        o.append(K.circle(118, 368, 3, P["teal_mid"], OUT, 1))
        o.append(K.rect(101, 392, 8, 5, P["steel_400"], OUT, 1))
        return "".join(o)

    def _motor(self):
        e = self.engine
        o = [K.poly(_pts([(128, 362), (170, 362), (176, 368), (176, 400),
                          (170, 406), (128, 406)]), P["steel_400"], OUT, 2)]
        o.append(K.poly(_pts([(128, 362), (170, 362), (172, 367), (128, 367)]),
                        P["steel_300"]))
        o.append(K.rect(128, 402, 48, 4, P["steel_600"]))
        # windings
        for wy in (368, 399):
            o.append(K.rect(134, wy, 36, 3, K.dither("amber", 3)))
        # rotor, seen end-on so the rotation is visible
        cx, cy, r = 152, 384, 13
        o.append(K.circle(cx, cy, r, P["steel_700"], OUT, 1))
        o.append(K.circle(cx, cy, r - 2, "none", P["steel_600"], 1))
        o.append(K.circle(cx, cy, 6, P["steel_300"], OUT, 1))
        ax = math.cos(e._theta * T.DEG) * 5.5
        ay = math.sin(e._theta * T.DEG) * 5.5
        o.append(K.line(cx - ax, cy - ay, cx + ax, cy + ay, P["cream"], 2))
        o.append(K.circle(cx, cy, 1.2, P["amber"]))
        # the eccentric pin, on the rotor face
        px = cx + e.pin[0] * 9.0
        py = cy + e.pin[1] * 9.0
        o.append(K.rect(px - 1.5, py - 1.5, 3, 3, P["amber_hi"], OUT, 1))
        return "".join(o)

    def _neck(self):
        n = T.NECK
        h = T.HANDLE
        x0 = h["x1"] - 10
        o = [K.poly(_pts([(x0, 360), (n["x1"], 353), (n["x1"], 373), (x0, 382)]),
                    P["steel_500"], OUT, 2),
             K.poly(_pts([(x0 + 3, 364), (n["x1"] - 2, 357), (n["x1"] - 2, 370),
                        (x0 + 3, 378)]), P["ink_800"]),
             K.poly(_pts([(x0, 360), (n["x1"], 353), (n["x1"], 356), (x0, 364)]),
                    P["steel_400"]),
             K.poly(_pts([(x0, 378), (n["x1"], 370), (n["x1"], 373), (x0, 382)]),
                    K.dither("steel_dk", 2))]
        for k in range(3):
            gx = x0 + 14 + k * 16
            o.append(K.line(gx, 361 + k, gx, 380 - k, P["steel_600"], 1, 0.7))
        return "".join(o)

    def _shaft(self):
        e = self.engine
        s = e.osc * 3.0
        o = [K.pline([(174, 384 + s * 0.4), (200, 384 + s * 0.7), (238, 381 + s)],
                     OUT, 5)]
        o.append(K.pline([(174, 384 + s * 0.4), (200, 384 + s * 0.7), (238, 381 + s)],
                         P["brass"], 3))
        o.append(K.pline([(176, 383 + s * 0.4), (200, 383 + s * 0.7), (237, 380 + s)],
                         P["amber_hi"], 1, 0.45))
        return "".join(o)

    def _head(self):
        e = self.engine
        h = T.HEAD
        s = e.osc * 2.4
        def sh(x):                       # shear: the head rocks on its mount
            return s * ((x - h["x0"]) / (h["x1"] - h["x0"]))
        body = [(h["x0"], h["y0"] + 4), (h["x1"] - 8, h["y0"]),
                (h["x1"], h["y0"] + 6), (h["x1"], h["y1"] - 6),
                (h["x1"] - 8, h["y1"]), (h["x0"], h["y1"] - 4)]
        o = [K.poly(_pts([(x, y + sh(x)) for x, y in body]), P["steel_500"], OUT, 2)]
        o.append(K.poly(_pts([(h["x0"], h["y0"] + 4), (h["x1"] - 8, h["y0"]),
                              (h["x1"] - 10, h["y0"] + 6), (h["x0"], h["y0"] + 10)]),
                        P["steel_400"]))
        # bristle plate
        o.append(K.poly(_pts([(h["x0"] + 2, h["y0"] + 2), (h["x1"] - 8, h["y0"] - 2),
                              (h["x1"] - 8, h["y0"] + 1), (h["x0"] + 2, h["y0"] + 5)]),
                        P["steel_300"]))
        # oscillation glyph: two arcs either side of the head
        for d in (-1, 1):
            ax = h["x1"] + 4
            ay = 372 + d * 6
            o.append(K.pline([(ax - 6, ay), (ax - 1, ay + d * 3), (ax + 3, ay)],
                             P["cream_deep"], 1))
            o.append(K.poly([(ax + 3, ay), (ax, ay + d * 4), (ax + 1, ay - d * 2)],
                            P["cream_deep"]))
        return "".join(o)

    def _bristles(self):
        """The bristle field as a mass, not a comb: a wall of strands whose
        tips follow the cusp train, so the brush visibly conforms to the tooth."""
        e = self.engine
        h = T.HEAD
        sweep = e.osc * 6.0
        x0, x1 = h["x0"] + 4, h["x1"] - 12
        if self._profile():
            t = T.TOOTH
            lo, hi = self._crown_span
            x0 = max(x0, t["x0"] + lo + 2)
            x1 = min(h["x1"] - 4, t["x0"] + hi - 2)
        plate = h["y0"] + 2.0
        o = []
        # the mass underneath, so gaps between strands read as depth not holes
        top = [(x + sweep, self.surf(x + sweep) + 2.0)
               for x in [x0 + i * 3.0 for i in range(int((x1 - x0) / 3.0) + 1)]]
        body = [(x0, plate), (x1, plate)] + list(reversed(top))
        o.append(K.poly(_pts(body), P["steel_500"]))
        # strands
        x = x0
        while x <= x1:
            tx = x + sweep
            ty = self.surf(tx) + 2.0
            col = P["steel_200"] if int((x - x0) / 2.4) % 2 else P["steel_300"]
            o.append(K.line(x, plate, tx, ty, col, 1))
            o.append(K.rect(tx - 0.5, ty - 1.0, 1.2, 1.2, P["white"]))
            x += 2.4
        o.append(K.poly(_pts(body), "none", OUT, 1))
        # a few longer tufts at the front for character
        for i in range(5):
            bx = x0 + 6 + i * 17.0
            tx = bx + sweep * 1.1
            ty = self.surf(tx) - 1.0
            o.append(K.pline([(bx, plate), (bx + sweep * 0.6, plate - 8), (tx, ty)],
                             P["steel_300"], 1.6))
            o.append(K.rect(tx - 0.9, ty - 1.6, 1.8, 1.8, P["white"]))
        return "".join(o)

    # ------------------------------------------------------------ effects
    def _effects(self, t):
        """Motion trails on the bristle tips when the sweep is fast on screen."""
        e = self.engine
        f = self.spec["machine"]["slowmo"]
        fac = 1.0
        for s in f:
            if s["start"] <= t < s["end"]:
                fac = float(s["factor"])
        if fac > 100:
            return ""
        a = min(0.55, (100.0 - fac) / 140.0)
        o = []
        for i in range(6):
            bx = T.HEAD["x0"] + 12 + i * 12
            ty = self.surf(bx) + 3
            d = e.osc * 5.0
            o.append(K.line(bx + d, ty, bx + d + (6 if d >= 0 else -6), ty,
                            P["cream"], 1, a))
        return "".join(o)

    # --------------------------------------------------------------- draw
    def part_svg(self, name, theta, t):
        """One part on its own, for measurement: the renderer asks the browser
        for this part's real bounding box and places labels against it."""
        self.engine.cycle(theta)
        if name == "tooth":
            return self._tooth() or (self._crown() + self._roots() + self._gum())
        fn = {"battery": self._battery, "board": self._board,
              "motor": self._motor, "neck": self._neck, "shaft": self._shaft,
              "head": self._head, "bristles": self._bristles,
              "gum": self._gum, "handle": self._handle}.get(name)
        return fn() if fn else ""

    def machine_svg(self, theta, t):
        e = self.engine
        e.cycle(theta)
        tooth = self._tooth()
        if tooth:
            parts = [self._backdrop(), self._panel(), tooth, self._plaque(t),
                     self._handle(), self._battery(),
                     self._board(), self._motor(), self._neck(), self._shaft(),
                     self._head(), self._bristles(), self._effects(t)]
        else:
            parts = [self._backdrop(), self._panel(), self._roots(),
                     self._crown(), self._plaque(t), self._gum(), self._handle(),
                     self._battery(), self._board(), self._motor(), self._neck(),
                     self._shaft(), self._head(), self._bristles(),
                     self._effects(t)]
        return '<g id="machine">%s</g>' % "".join(parts)
