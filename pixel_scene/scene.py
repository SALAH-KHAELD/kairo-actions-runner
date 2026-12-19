"""Scene composer: spec + time -> one SVG frame.

The archetype owns the machine. This module owns the clock, the furniture
order, and the transitions, so every archetype gets the same channel chrome.

An archetype supplies five things:
    motor_rpm()            the speed that drives the one angle everything uses
    defs()                 <defs> content (dither + grid patterns)
    machine_svg(theta, t)  the drawing
    row_svg(y)             the instrument strip under the stage
    phase_state(t)         (active_index, progress, mode) for the phase bar
and an `engine` that answers metric(name) and graph_traces(w, h).
"""

import math

from design_system import PALETTE as P, LAYOUT, LOGICAL_W, LOGICAL_H
import components as C
import svgkit as K

from archetypes.mechanical_cutaway import MechanicalCutaway
from archetypes.electric_toothbrush import ElectricToothbrush
from archetypes.generic_diagram import GenericDiagram

ARCHETYPES = {
    "mechanical_cutaway": MechanicalCutaway,
    "electric_toothbrush": ElectricToothbrush,
    "generic_diagram": GenericDiagram,
}


class Scene:
    def __init__(self, spec):
        self.spec = spec
        self.duration = float(spec["duration"])
        self.archetype = ARCHETYPES[spec["archetype"]](spec)
        self._theta_table = self._build_theta_table()
        # filled by the render pass: real bounding boxes and text widths,
        # measured in the browser. Empty here means the declared anchors are
        # the fallback, which is what api.py uses when there is no browser.
        self.part_boxes = {}
        self.text_widths = {}

    # ------------------------------------------------------------- clock
    def _slowmo_factor(self, t):
        segs = self.spec["machine"].get("slowmo") or []
        for s in segs:
            if s["start"] <= t < s["end"]:
                return float(s["factor"])
        return float(segs[-1]["factor"]) if segs else 1.0

    def _build_theta_table(self):
        """Integrate drive speed so theta(t) is exact and frame-independent."""
        step = 1.0 / 240.0
        n = int(math.ceil(self.duration / step)) + 2
        rpm = float(self.archetype.motor_rpm())
        tab = [0.0]
        th = 0.0
        for i in range(n):
            t = i * step
            th += rpm * 6.0 / self._slowmo_factor(t + step * 0.5) * step
            tab.append(th)
        self._tab_step = step
        return tab

    def theta_at(self, t):
        x = max(0.0, t) / self._tab_step
        i = int(x)
        if i >= len(self._theta_table) - 1:
            return self._theta_table[-1]
        fr = x - i
        return K.lerp(self._theta_table[i], self._theta_table[i + 1], fr)

    # ------------------------------------------------------------- parts
    def _captions(self, t):
        caps = self.spec["header"].get("captions", [])
        best, best_op = None, 0.0
        for c in caps:
            op = K.window(t, c["start"], c["end"] - c["start"], fade=0.22)
            if op > best_op:
                best, best_op = c, op
        if best is None:
            return None, 0.0
        return best["text"], best_op

    def _readings(self):
        e = self.archetype.engine
        out = []
        for r in self.spec["hud"]["readings"]:
            src = r.get("source", "literal")
            val = r.get("value", "0")
            if src != "literal":
                got = e.metric(src)
                if got is not None:
                    val = got
            out.append((str(val), r["label"], P[r.get("color", "amber")]))
        return out

    def _callouts(self, t, s=1.0, ap=None, off=(0.0, 0.0)):
        """Labels in the furniture layer, so their text never scales.

        A label is one unit: a framed box, a leader, and the text inside the
        box. The box is what gets placed, from measured geometry, and it never
        sits on a part or on another label. If no place exists it is dropped
        whole: there is no path that draws the text without its box.
        """
        ax, ay = ap or (0.0, 0.0)
        ox, oy = off
        fx0, fy0 = LAYOUT["frame_inset"] + 2, LAYOUT["stage_top"] - 6
        fx1, fy1 = LOGICAL_W - LAYOUT["frame_inset"] - 2, LAYOUT["stage_bottom"] + 4
        bounds = (fx0, fy0, fx1, fy1)
        placed = []
        o = []
        self.debug_labels = []
        self.debug_dropped = []
        # every part box, in screen coordinates, for this frame
        parts = []
        stage_area = (bounds[2] - bounds[0]) * (bounds[3] - bounds[1])
        for nm in (self.part_boxes or {}):
            ob = self.part_box(nm)
            if not ob:
                continue
            if (ob[2] - ob[0]) * (ob[3] - ob[1]) > 0.35 * stage_area:
                continue          # a box that fills the stage is the drawing
            p0 = self._xfo(ob[0], ob[1], s, ax, ay, off)
            p1 = self._xfo(ob[2], ob[3], s, ax, ay, off)
            parts.append((p0[0], p0[1], p1[0], p1[1]))
        for i, c in enumerate(self.spec.get("callouts", [])):
            op = K.window(t, c["start"], c["end"] - c["start"], fade=0.3)
            if op <= 0.001:
                continue
            draw = K.ease_out(K.clamp((t - c["start"]) / 0.45))
            part = c.get("part")
            pb = self.part_box(part) if part else None
            if pb is None:
                # older specs name an anchor point; take the smallest measured
                # part that contains it, so the box is still placed against
                # real geometry instead of a guess
                anchor0 = c.get("anchor")
                if anchor0:
                    axp, ayp = float(anchor0[0]), float(anchor0[1])
                    best = None
                    stage_area = ((bounds[2] - bounds[0]) *
                                  (bounds[3] - bounds[1]))
                    for nm in (self.part_boxes or {}):
                        ob = self.part_box(nm)
                        if not ob:
                            continue
                        if (ob[2] - ob[0]) * (ob[3] - ob[1]) > 0.35 * stage_area:
                            continue        # that is the drawing, not a part
                        if ob[0] <= axp <= ob[2] and ob[1] <= ayp <= ob[3]:
                            area = (ob[2] - ob[0]) * (ob[3] - ob[1])
                            if best is None or area < best[0]:
                                best = (area, ob)
                    if best:
                        pb = best[1]
            if pb is None:
                anchor0 = c.get("anchor", [180, 340])
                axp, ayp = float(anchor0[0]), float(anchor0[1])
                pb = (axp - 14.0, ayp - 10.0, axp + 14.0, ayp + 10.0)
            b0 = self._xfo(pb[0], pb[1], s, ax, ay, off)
            b1 = self._xfo(pb[2], pb[3], s, ax, ay, off)
            box = (b0[0], b0[1], b1[0], b1[1])
            anchor = ((box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0)
            others = [p for p in parts if p != box]
            tw = self.text_widths.get(str(i))
            if tw is None:
                tw = len(str(c["text"])) * 5.4
            pref = c.get("side", "auto")
            pl = [r[0] for r in placed]
            size = None
            rect, side = C.label_rect(box, tw, pref, bounds,
                                      others=others, placed=pl)
            if rect is None:
                tw_s = self.text_widths.get(str(i) + "s") or tw * 0.9
                rect, side = C.label_rect(box, tw_s, pref, bounds, pad=8,
                                          height=14, others=others, placed=pl)
                size = 9.0
            if rect is None:
                tw_s = self.text_widths.get(str(i) + "s") or tw * 0.9
                rect, side = C.label_rect_search(box, tw_s, bounds,
                                                 others=others, placed=pl)
                size = 9.0
            if rect is None:
                self.debug_dropped.append(i)  # dropped whole: box and text
                continue
            placed.append((rect, len(o)))
            self.debug_labels.append({"i": i, "rect": rect, "part": box,
                                      "parts": list(parts), "size": size})
            o.append(C.label_box(c["text"], rect, anchor, opacity=op,
                                 draw=draw, side=side, size=size, tag=i))
        return "".join(o)

    def _title(self, t):
        ti = self.spec.get("title")
        if not ti:
            return "", 0.0
        p = K.clamp((t - ti["start"]) / 0.55)
        if p <= 0:
            return "", 0.0
        return C.title_card(ti["lines"], LAYOUT["title_center_y"],
                            K.ease_out_back(p)), K.clamp(p * 1.6)

    # ------------------------------------------------------------ camera
    def wanted_parts(self):
        names = set(getattr(self.archetype, "ANCHORS", {}))
        names.update(getattr(self.archetype, "PARTS", []))
        for c in self.spec.get("camera") or []:
            if isinstance(c, dict) and c.get("anchor"):
                names.add(c["anchor"])
        for c in self.spec.get("callouts") or []:
            if isinstance(c, dict) and c.get("part"):
                names.add(c["part"])
        return sorted(names)

    def part_box(self, name):
        """The part's bounding box in logical pixels. Measured in the browser
        when the render pass supplied it, otherwise the declared anchor with a
        small default box around it."""
        b = (self.part_boxes or {}).get(name)
        if b:
            return tuple(float(v) for v in b)
        a = getattr(self.archetype, "ANCHORS", {}).get(name)
        if not a:
            return None
        x, y = float(a[0]), float(a[1])
        return (x - 14.0, y - 10.0, x + 14.0, y + 10.0)

    def _near_union(self, box, skip, margin=40.0):
        """The subject plus every measured part within `margin` of it."""
        g = list(box)
        for nm, ob in (self.part_boxes or {}).items():
            if nm == skip:
                continue
            b = self.part_box(nm)
            if not b:
                continue
            if (b[0] - g[2] <= margin and g[0] - b[2] <= margin and
                    b[1] - g[3] <= margin and g[1] - b[3] <= margin):
                g = [min(g[0], b[0]), min(g[1], b[1]),
                     max(g[2], b[2]), max(g[3], b[3])]
        return tuple(g)

    def part_point(self, name):
        b = self.part_box(name)
        if not b:
            return None
        return ((b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0)

    def _stage_window(self):
        i = LAYOUT["frame_inset"] + 1
        return (i, LAYOUT["stage_top"], LOGICAL_W - i, LAYOUT["stage_bottom"])

    def _camera(self, t):
        """Eased push-in on one part. Returns (scale, anchor, (dx, dy)).

        The subject is never cut: the scale is capped so the anchored part can
        fit the stage window at all, and the transform is then shifted so that
        part's measured box sits fully inside it. A push-in that decapitates
        the thing it points at is worse than no push-in."""
        for c in self.spec.get("camera") or []:
            s0 = float(c["start"])
            a = float(c.get("in", 0.5))
            h = float(c.get("hold", 1.0))
            b = float(c.get("out", 0.5))
            if not (s0 <= t <= s0 + a + h + b):
                continue
            z = float(c["zoom"])
            if a > 0 and t < s0 + a:
                p = K.ease_out(K.clamp((t - s0) / a))
            elif t <= s0 + a + h:
                p = 1.0
            elif b > 0:
                p = 1.0 - K.ease_in(K.clamp((t - (s0 + a + h)) / b))
            else:
                p = 0.0
            pt = self.part_point(c["anchor"])
            if not pt:
                return 1.0, None, (0.0, 0.0)
            s = 1.0 + (z - 1.0) * p
            ax, ay = pt
            dx = dy = 0.0
            pb = self.part_box(c["anchor"])
            if pb and s > 1.0001:
                win = self._stage_window()
                m = 6.0
                win = (win[0] + m, win[1] + m, win[2] - m, win[3] - m)

                def fit(box):
                    return min((win[2] - win[0]) / max(1e-3, box[2] - box[0]),
                               (win[3] - win[1]) / max(1e-3, box[3] - box[1]))

                # mandatory: the subject itself is never cut
                s = min(s, max(1.0, fit(pb)))
                # preferred: keep the parts right around it in frame too, as
                # long as that still leaves a real push-in
                grp = self._near_union(pb, c["anchor"], margin=40.0)
                s_grp = min(s, max(1.0, fit(grp)))
                if s_grp >= 1.25:
                    s = s_grp
                target = grp if fit(grp) >= s else pb
                q0x = ax + (target[0] - ax) * s
                q1x = ax + (target[2] - ax) * s
                q0y = ay + (target[1] - ay) * s
                q1y = ay + (target[3] - ay) * s
                dx = max(min(0.0, win[2] - q1x), min(0.0, win[0] - q0x))
                dy = max(min(0.0, win[3] - q1y), min(0.0, win[1] - q0y))
            return s, pt, (dx, dy)
        return 1.0, None, (0.0, 0.0)

    @staticmethod
    def _xf(x, y, s, ax, ay):
        return (ax + (x - ax) * s, ay + (y - ay) * s)

    def _xfo(self, x, y, s, ax, ay, off=(0.0, 0.0)):
        """Same transform as the stage group, including its clamp shift."""
        px, py = self._xf(x, y, s, ax, ay)
        return (px + off[0], py + off[1])

    # ------------------------------------------------------------- frame
    def frame(self, t):
        spec = self.spec
        theta = self.theta_at(t)
        self.archetype.engine.set_theta(theta)

        cap_text, cap_op = self._captions(t)
        title_svg, title_op = self._title(t)

        body = []
        body.append('<g id="ground">%s%s</g>' % (
            K.ground_texture(),
            '<rect width="360" height="640" fill="url(#grid-dot)" opacity="0.35"/>'))
        body.append(C.frame())
        s, ap, (cdx, cdy) = self._camera(t)
        machine = self.archetype.machine_svg(theta, t)
        if s > 1.0001 and ap:
            tx = ap[0] * (1.0 - s) + cdx
            ty = ap[1] * (1.0 - s) + cdy
            body.append('<g id="camerastage" clip-path="url(#stageclip)" '
                        'transform="translate(%s,%s) scale(%s)">%s</g>'
                        % (K.f(tx), K.f(ty), K.f(s), machine))
        else:
            body.append(machine)

        # HUD
        gx, gy = LAYOUT["hud_x"], LAYOUT["hud_top"]
        gw = LAYOUT["hud_w"]
        traces = self.archetype.engine.graph_traces(gw - 10, LAYOUT["hud_graph_h"] - 5)
        body.append(C.hud_panel(gx, gy, gw, LAYOUT["hud_graph_h"], traces,
                                self._readings(), live=0.9))

        # slow-mo chip on the left edge, beside the machine
        f = self._slowmo_factor(t)
        body.append(C.slowmo_chip(12, LAYOUT["stage_top"] + 34, int(round(f))))

        # instrument strip under the stage
        body.append(self.archetype.row_svg(LAYOUT["firing_y"]))

        # stage bar
        active, prog, mode = self.archetype.phase_state(t)
        body.append(C.phase_bar(LAYOUT["hud_x"], LAYOUT["phase_y"],
                                LAYOUT["hud_w"], active, prog,
                                labels=spec["theme"].get("phase_labels"),
                                mode=mode))

        body.append(self._callouts(t, s, ap, (cdx, cdy)))

        # scrim under the title card: dims the whole scene, keeps the card legible
        if title_op > 0:
            body.append(K.rect(0, 0, LOGICAL_W, LOGICAL_H, P["ink_950"],
                               opacity=0.80 * min(1.0, title_op)))

        # header
        if cap_text:
            rise = 3.0 * (1.0 - K.ease_out(K.clamp(cap_op)))
            body.append(C.header_block(cap_text, spec["header"].get("badge"),
                                       opacity=cap_op, rise=rise))

        body.append(title_svg)
        body.append(C.watermark(spec.get("watermark")))

        return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" '
                'width="%d" height="%d"><defs>%s</defs>%s</svg>'
                % (LOGICAL_W, LOGICAL_H, LOGICAL_W, LOGICAL_H,
                   self.archetype.defs() + self._stage_clip(), "".join(body)))

    def _stage_clip(self):
        inset = LAYOUT["frame_inset"] + 1
        return ('<clipPath id="stageclip"><rect x="%d" y="%d" width="%d" '
                'height="%d"/></clipPath>'
                % (inset, LAYOUT["stage_top"] - 4,
                   LOGICAL_W - 2 * inset, LAYOUT["stage_bottom"] -
                   LAYOUT["stage_top"] + 4))

    # ------------------------------------------------------------- html
    def html(self, css_href=None):
        return None
