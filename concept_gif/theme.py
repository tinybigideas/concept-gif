"""Visual theme measured from the reference animations.

The reference clips are 264x198 px panels (4:3), 25 fps, 4.8 s loops, strictly
greyscale. Everything here is expressed in those native "design units" and
scaled up at render time, so proportions stay identical at any output size.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from importlib import resources

from PIL import ImageFont

BASE_W = 264
BASE_H = 198

# Palette (greyscale only, sampled from the reference frames).
BG = 255          # background
INK = 17          # near-black: active tokens, filled boxes
TITLE = 0         # title text
DARK = 60         # outlines of boxes and slots
MID = 137         # mid-grey tokens (e.g. cached prompt tokens)
LIGHT = 194       # light-grey tokens (e.g. previously computed tokens)
PALE = 222        # faint fills, inactive bars
HAIRLINE = 226    # thin tracks and grid lines
LABEL = 150       # small secondary labels
FAINT_LABEL = 185 # captions under diagrams

# Typography in design units.
TITLE_SIZE = 15.0
TITLE_WEIGHT = 600
TITLE_X = 10.0
TITLE_BASELINE = 21.5
LABEL_SIZE = 8.5
LABEL_WEIGHT = 500

# Shape geometry in design units.
TOKEN = 15.0
TOKEN_GAP = 4.0
RADIUS = 2.5
BOX_RADIUS = 4.0
STROKE = 1.0


@dataclass(frozen=True)
class Theme:
    scale: int = 3
    supersample: int = 2
    width: int | None = None
    height: int | None = None

    @property
    def unit(self) -> float:
        """Pixels per design unit on the supersampled canvas."""
        if self.width:
            return float(self.width / BASE_W * self.supersample)
        return float(self.scale * self.supersample)

    @property
    def out_size(self) -> tuple[int, int]:
        if self.width and self.height:
            return self.width, self.height
        return BASE_W * self.scale, BASE_H * self.scale


def _font_path() -> str:
    return str(resources.files("concept_gif").joinpath("fonts/Geist-VariableFont_wght.ttf"))


@lru_cache(maxsize=64)
def font(size_px: int, weight: int) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(_font_path(), size_px)
    f.set_variation_by_axes([weight])
    return f


def grey(value: float, alpha: float = 1.0) -> tuple[int, int, int, int]:
    v = int(round(max(0.0, min(255.0, value))))
    return (v, v, v, int(round(max(0.0, min(1.0, alpha)) * 255)))


def mix(a: float, b: float, t: float) -> float:
    return a + (b - a) * max(0.0, min(1.0, t))
