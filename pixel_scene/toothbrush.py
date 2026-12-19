"""Kinematics for an oscillating-rotating electric toothbrush.

One rotor revolution is one full head cycle (out and back), which is how a
brushing head is actually driven: an eccentric pin on the motor drives a yoke,
the yoke rocks the shaft, the shaft carries the head.

Everything is driven by a single angle, exactly like the engine archetype, so
the slow-motion chip never lies: the head really does move at the rate the
HUD says.
"""

import math

DEG = math.pi / 180.0

# ---------------------------------------------------------------- geometry
# All in logical pixels. The design system owns the canvas; this owns the part.
HANDLE = dict(x0=32, x1=186, y0=340, y1=404)
NECK = dict(x0=186, x1=240)
HEAD = dict(x0=240, x1=330, y0=350, y1=376)
PLATE_Y = 350.0
TOOTH = dict(x0=250, x1=338, gum_top=226, gum_bot=248, crown_top=274, surf=308,
             amp=10.0, period=15.0)
PANEL = dict(x=66, y=218, w=130, h=94)


def crown_bottom(x):
    """The occlusal surface: a smooth cusp train, 314 at the valleys and 322 at
    the cusps. Bristle tips follow this curve, which is what makes the field
    read as a brush conforming to a tooth."""
    t = TOOTH
    return t["surf"] + t["amp"] * (1.0 - math.cos(2.0 * math.pi * (x - t["x0"]) / t["period"]))


class Drive:
    def __init__(self, strokes_per_sec=292.0, amplitude_deg=28.0, pressure_n=1.6,
                 battery_pct=82, seed=1):
        self.strokes = float(strokes_per_sec)
        self.cycles = self.strokes / 2.0          # one cycle = right + left
        self.rpm = self.cycles * 60.0             # rotor: one rev per cycle
        self.amplitude = float(amplitude_deg)
        self.pressure = float(pressure_n)
        self.battery = int(battery_pct)
        self.seed = int(seed)
        self._theta = 0.0
        self.osc = 0.0
        self.angle = 0.0
        self.pin = (0.0, 0.0)

    # -- cycle ------------------------------------------------------------
    def set_theta(self, theta_deg):
        self._theta = theta_deg

    def cycle(self, theta_deg):
        self._theta = theta_deg
        r = theta_deg * DEG
        self.osc = math.sin(r)
        self.angle = self.amplitude * self.osc
        self.pin = (math.cos(r), math.sin(r))
        # the head presses a little harder at the extremes of the sweep
        self.pressure_now = self.pressure + 0.18 * abs(self.osc)
        return self

    # -- queries ----------------------------------------------------------
    def metric(self, name):
        if name == "strokes":
            return int(round(self.strokes))
        if name == "amplitude":
            return int(round(2.0 * self.amplitude))
        if name == "pressure":
            return "%.1f" % self.pressure_now
        if name == "rpm":
            return int(round(self.rpm))
        if name == "battery":
            return "%d" % self.battery
        return None

    def graph_traces(self, w, h):
        """Two scrolling traces: the head angle (one cycle per revolution) and
        the rotor, which is the thing that is actually turning."""
        mid = h / 2.0
        amp = (h - 8.0) / 2.0
        th = self._theta * DEG
        traces = []

        k = 2.0 * math.pi * 2.6 / w          # ~2.6 head cycles across the well
        pts = []
        for i in range(65):
            x = w * i / 64.0
            d = (w - x)
            y = mid - amp * math.sin(th - d * k)
            pts.append((x, y))
        traces.append((pts, "#F5E9B6"))

        k2 = 2.0 * math.pi * 7.0 / w          # the rotor, much faster
        pts2 = []
        for i in range(65):
            x = w * i / 64.0
            u = ((th - (w - x) * k2) / (2.0 * math.pi)) % 1.0
            pts2.append((x, mid + amp * 0.62 - amp * 1.24 * u))
        traces.append((pts2, "#79C3D8"))
        return traces
