"""Kinematics for the V8 cutaway.

This is the part that has to be *right*, because a viewer who knows engines
reads it instantly if it is wrong. So the motion is a real slider-crank, the
four throws sit on a cross-plane crank, two rods share every throw, and the
firing order drives the phases instead of being drawn on top.

All lengths are logical pixels. Origin is the top-left of the 360x640 canvas.
"""

import math

from design_system import PALETTE

DEG = math.pi / 180.0

# --- fixed geometry of the drawn machine ----------------------------------
CRANK = (180.0, 398.0)
TILT = 30.0                       # bank angle from vertical
BANK_U = {                        # unit vector along each bank, outward
    "L": (-math.sin(TILT * DEG), -math.cos(TILT * DEG)),
    "R": (math.sin(TILT * DEG), -math.cos(TILT * DEG)),
}
BANK_N = {                        # unit vector across the bank, outward
    "L": (-math.cos(TILT * DEG), math.sin(TILT * DEG)),
    "R": (math.cos(TILT * DEG), math.sin(TILT * DEG)),
}
BORE_D = [64.0, 98.0, 132.0, 166.0]   # chamber centres, distance from crank
BORE_LEN = 34.0
BORE_W = 30.0
PISTON_LEN = 12.0
PISTON_W = 21.0
THROW_R = 9.0
JOURNAL_GAP = 13.0
FLYWHEEL_R = 34.0
BLOCK_D = (44.0, 190.0)           # block extent along the bank
BLOCK_W = 34.0                    # block half-width

# 4-stroke phase names, index = stroke number from the fire event
STROKE_PHASE = {0: 2, 1: 3, 2: 0, 3: 1}   # power, exhaust, intake, compression


def vadd(a, b):
    return (a[0] + b[0], a[1] + b[1])


def vmul(a, k):
    return (a[0] * k, a[1] * k)


def at(bank, d, w=0.0):
    """Point at distance `d` along a bank, offset `w` across it."""
    u, n = BANK_U[bank], BANK_N[bank]
    return (CRANK[0] + u[0] * d + n[0] * w,
            CRANK[1] + u[1] * d + n[1] * w)


class Cylinder:
    __slots__ = ("num", "bank", "k", "p", "pin_phase", "journal", "alpha",
                 "stroke", "phase", "piston_d", "piston_c", "pin", "crank_pin",
                 "spark", "intake", "exhaust", "fired")

    def __repr__(self):
        return "<cyl %d %s%d p%d>" % (self.num, self.bank, self.k, self.p)


class Engine:
    """A cross-plane V8 driven by one crank angle.

    spec.firing_order decides everything: which cylinder fires when, which
    throw it sits on, and therefore where its piston is.
    """

    def __init__(self, firing_order, rpm=6600.0):
        self.order = list(firing_order)
        self.rpm = float(rpm)
        self.cyls = []
        seen = {"L": 0, "R": 0}
        for p, num in enumerate(self.order):
            bank = "R" if num % 2 == 1 else "L"
            k = seen[bank]
            seen[bank] += 1
            c = Cylinder()
            c.num = num
            c.bank = bank
            c.k = k
            c.p = p
            # pin phase: TDC exactly when this cylinder fires
            c.pin_phase = (-90.0 * p) % 360.0
            c.journal = p % 4
            self.cyls.append(c)
        # sanity: the two cylinders sharing a journal must share a pin phase
        for j in range(4):
            ph = {round(c.pin_phase, 3) for c in self.cyls if c.journal == j}
            assert len(ph) == 1, "journal %d has inconsistent phases" % j

    # -- cycle ------------------------------------------------------------
    def cycle(self, theta_deg):
        """Advance every cylinder to crank angle theta (degrees)."""
        self._theta = theta_deg % 720.0
        for c in self.cyls:
            a = (theta_deg + c.pin_phase) % 720.0
            c.alpha = a
            c.stroke = int(a // 180.0) % 4
            c.phase = STROKE_PHASE[c.stroke]
            # piston distance along its bank: TDC at alpha 0
            c.piston_d = BORE_D[c.k] + THROW_R * math.cos(a * DEG)
            c.piston_c = at(c.bank, c.piston_d)
            c.pin = at(c.bank, c.piston_d - PISTON_LEN * 0.5 + 1.0)
            c.crank_pin = self.crank_pin(c)
            # valves: intake open on stroke 2, exhaust on stroke 1
            c.intake = _valve_lift(a, 360.0)
            c.exhaust = _valve_lift(a, 180.0)
            # spark just before TDC
            c.spark = _spark(a)
            c.fired = a < 90.0
        return self.cyls

    def crank_pin(self, c):
        th = (self._theta + c.pin_phase) * DEG
        jx = CRANK[0] + (c.journal - 1.5) * JOURNAL_GAP
        return (jx + THROW_R * math.cos(th), CRANK[1] + THROW_R * math.sin(th))

    # -- queries ----------------------------------------------------------
    def set_theta(self, theta_deg):
        self._theta = theta_deg % 720.0

    def firing_cylinder(self):
        for c in self.cyls:
            if c.alpha < 90.0:
                return c
        return self.cyls[0]

    def bang_index(self):
        """Which slot of the 8-step firing cycle we are in."""
        return int(self._theta // 90.0) % 8

    def metric(self, name):
        if name == "rpm":
            return int(round(self.rpm))
        if name == "bangs":
            return int(round(self.bangs_per_sec()))
        return None

    def rpm_scale(self):
        return 1.0

    def bangs_per_sec(self):
        # 4-stroke V8: 4 power strokes per crank revolution -> rpm/15
        return self.rpm / 15.0

    def graph_traces(self, w, h, n_pulses=8):
        """The scrolling bang trace. One pulse per 90 degrees of crank."""
        slot = w / float(n_pulses)
        phase = (self._theta / 90.0) % 1.0
        offset = -phase * slot
        traces = []
        for i in range(n_pulses + 1):
            p = (self.bang_index() + i) % 8
            col = PALETTE["amber"] if self.cyls[p].fired else PALETTE["teal"]
            x0 = offset + i * slot
            pts = []
            steps = 14
            for s in range(steps + 1):
                xx = x0 + (s / float(steps)) * slot
                u = s / float(steps)
                base, peak = h - 3.0, 3.5
                if u < 0.07:
                    y = base - (base - peak) * (u / 0.07)
                else:
                    y = base - (base - peak) * (0.34 + 0.66 * math.exp(-(u - 0.07) * 6.0))
                pts.append((xx, y))
            traces.append((pts, col))
        # keep the drawing inside the well
        clipped = []
        for pts, col in traces:
            seg = [(x, y) for (x, y) in pts if -2 <= x <= w + 2]
            if len(seg) > 1:
                clipped.append((seg, col))
        return clipped


def _valve_lift(alpha, start):
    """0..1 valve lift across a 180 degree window starting at `start`."""
    d = (alpha - start) % 720.0
    if d > 180.0:
        return 0.0
    return math.sin((d / 180.0) * math.pi) ** 0.7


def _spark(alpha):
    """Short, sharp flash just after TDC on the power stroke."""
    if alpha > 70.0:
        return 0.0
    return max(0.0, 1.0 - (alpha / 26.0)) ** 1.5
