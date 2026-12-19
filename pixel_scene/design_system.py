"""Design system tokens for the pixel-art explainer channel.

One source of truth. Every scene, every archetype, every HUD part reads from
here so that two videos never look like two channels.

Extracted from the reference set (42s V8 engine cutaway, the ENGINEEREDWITHIN1
still, and the PHARMA_PIXEL_K sleep-paralysis short):

  * ground is a near-black violet charcoal, never pure black
  * one cream, one lemon, one amber, one rust, one teal, one steel ramp
  * text is Arabic (heavy geometric) + Latin (geometric caps, letterspaced)
  * numbers are a hand-drawn 5x7 bitmap face, never a real font
  * everything sits on a 4px grid inside 20px margins
  * shapes are flat, 2px dark outlines, no gradients except dithered ramps

All units are LOGICAL pixels. The logical canvas is 360x640 and is rendered
once, then upscaled x3 with nearest-neighbour to 1080x1920. That upscale is
what gives the pixel stair-stepping on shapes and on type.
"""

# --------------------------------------------------------------------------
# canvas
# --------------------------------------------------------------------------
LOGICAL_W = 360
LOGICAL_H = 640
SCALE = 3
OUTPUT_W = LOGICAL_W * SCALE   # 1080
OUTPUT_H = LOGICAL_H * SCALE   # 1920
FPS = 30

GRID = 4
MARGIN_X = 20
MARGIN_TOP = 20
MARGIN_BOTTOM = 24

# --------------------------------------------------------------------------
# palette
# --------------------------------------------------------------------------
PALETTE = {
    # ground: violet-tinted charcoal. Sampled #0E0D11 / #141317 / #1C1B1F.
    "ink_950": "#08070B",
    "ink_900": "#0E0D11",
    "ink_850": "#111014",
    "ink_800": "#141317",
    "ink_700": "#1C1B1F",
    "ink_600": "#232226",
    "ink_500": "#2A282E",
    "ink_400": "#363439",

    # steel: the machine. Sampled #232A30 / #3F4E58 / #767E81.
    "steel_800": "#1A2126",
    "steel_700": "#232D33",
    "steel_600": "#2E3B43",
    "steel_500": "#3F4E58",
    "steel_400": "#556873",
    "steel_300": "#6E7F88",
    "steel_200": "#8D9CA3",

    # cream: every piece of type that is not an accent. Sampled #F5E7AE.
    "cream": "#F5E9B6",
    "cream_dim": "#C9BE93",
    "cream_deep": "#8E8461",

    # lemon: the badge / tag colour. Sampled #F0F070.
    "lemon": "#F2EE6E",
    "lemon_dim": "#9E9B45",

    # amber: the highlight, the flame, the numbers. Sampled #F0A030.
    "amber": "#F5A93B",
    "amber_hi": "#FFD98A",
    "amber_mid": "#E07C1E",
    "amber_deep": "#8A4A12",

    # rust: outlines on emphasised type, the burnt side of the palette.
    "rust": "#A8381C",
    "rose": "#E8A0A0",
    "rose_deep": "#B4655F",
    "rust_deep": "#5A2314",

    # teal: the cold phase, the intake, the secondary readout. #79C3D8.
    "teal": "#79C3D8",
    "teal_mid": "#3E8A9B",
    "teal_deep": "#1E4A55",

    # brass: rails, pipes, plaques. #C08A4A.
    "brass": "#C08A4A",
    "brass_deep": "#7A5228",

    "white": "#FBF7E8",
    "none": "none",
}

# The four stroke phases, each with a lit and an unlit tone.
# Order is the 4-stroke cycle: intake, compression, power, exhaust.
PHASES = [
    {"key": "intake",      "label": "شفط",    "lit": PALETTE["teal"],   "dim": PALETTE["teal_deep"],
     "ink": "#0B2229", "dither": "teal",   "deep": "#1B5464"},
    {"key": "compression", "label": "كبس",    "lit": PALETTE["cream"],  "dim": "#4A4636",
     "ink": "#1A1913", "dither": "cream",  "deep": "#3C3826"},
    {"key": "power",       "label": "انفجار", "lit": PALETTE["amber"],  "dim": "#4E3A16",
     "ink": "#22150A", "dither": "amber",  "deep": "#6E4012"},
    {"key": "exhaust",     "label": "طرد",    "lit": PALETTE["rust"],   "dim": "#3A1D12",
     "ink": "#1A0C08", "dither": "rust",   "deep": "#522016"},
]

# Bank colours used by the firing-order row: right bank amber, left bank teal.
BANK_COLOR = {"R": PALETTE["amber"], "L": PALETTE["teal"]}

# --------------------------------------------------------------------------
# type scale (logical px)
# --------------------------------------------------------------------------
FONT_AR = "'Alexandria', 'Noto Sans Arabic', sans-serif"
FONT_LAT = "'Montserrat', 'DejaVu Sans', sans-serif"

TYPE = {
    # role: (family, size, weight, letter-spacing, line-height)
    "caption":      (FONT_AR, 20.0, 700, 0.0, 26.0),
    "caption_emph": (FONT_AR, 20.0, 800, 0.0, 26.0),
    "badge":        (FONT_LAT, 8.6, 600, 2.0, 10.0),
    "hud_label":    (FONT_LAT, 7.4, 500, 1.3, 9.0),
    "phase":        (FONT_AR, 12.0, 700, 0.0, 15.0),
    "callout":      (FONT_AR, 10.0, 700, 0.0, 13.0),
    "title":        (FONT_AR, 27.0, 800, 0.0, 32.0),
    "watermark":    (FONT_LAT, 6.8, 600, 1.2, 8.0),
    "slowmo":       (FONT_LAT, 7.6, 600, 1.1, 9.0),
}

# --------------------------------------------------------------------------
# spacing scale
# --------------------------------------------------------------------------
SPACE = {"xxs": 2, "xs": 4, "sm": 6, "md": 8, "lg": 12, "xl": 16, "xxl": 20, "xxxl": 32}

# --------------------------------------------------------------------------
# layout: the fixed skeleton. Archetypes may not move these.
# --------------------------------------------------------------------------
LAYOUT = {
    "frame_inset": 9,          # thin inner rule
    "caption_top": 30,
    "caption_max_w": 316,
    "badge_gap": 7,            # gap under the caption
    "hud_top": 112,            # HUD panel
    "hud_x": 22,
    "hud_w": 316,
    "hud_graph_h": 40,
    "hud_read_h": 24,
    "stage_top": 208,          # where the machine lives
    "stage_bottom": 468,
    "firing_y": 474,           # firing-order row
    "phase_y": 504,            # phase bar track
    "phase_label_y": 524,
    "title_center_y": 300,
    "watermark_y": 616,
}

# stroke weights
STROKE = {"hair": 1, "thin": 1, "outline": 2, "heavy": 3}


def tok(name):
    return PALETTE[name]


def phase(i):
    return PHASES[i % 4]
