"""Measure a schematic MRE image without any knowledge of the generator.

Uses only the documented image convention of the sequence (``schematic-T2-coronal``): fluid
(lumen) is bright, wall intermediate, background dark, bowel runs left-right. Measurements:
wall thickness, minimum lumen diameter (stricture), maximum upstream lumen (dilatation), wall
brightness (oedema proxy), and three artefact/wrong-region scores.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

LUMEN_MIN, WALL_MIN = 0.80, 0.30
WALL_BASE, WALL_OEDEMA_RANGE = 0.45, 0.25  # documented wall brightness convention
_PERIOD_BAND = (15, 30)


@dataclass(frozen=True)
class ImageMeasures:
    """Measurements and quality scores for one image (mm unless noted)."""

    wall_mm: float
    lumen_min_mm: float
    upstream_mm: float
    oedema: float
    mean_lumen_mm: float
    colon_amp_mm: float
    ghost_corr: float
    banding_std: float
    dropout_gap: float
    bowel_found: bool


def _smooth(x: NDArray[np.float64], k: int = 5) -> NDArray[np.float64]:
    pad = k // 2
    xp = np.pad(x, pad, mode="edge")
    return np.array([np.median(xp[i : i + k]) for i in range(x.shape[0])])


def measure_image(arr: NDArray[np.uint8], spacing_mm: float) -> ImageMeasures:
    """Measure one image (2-D uint8) given its pixel spacing."""
    f = arr.astype(float) / 255.0
    h, w = f.shape
    g = f - f.mean(axis=1, keepdims=True)
    energy = float((g * g).sum()) or 1.0
    ghost = max(float((g[: h - lag] * g[lag:]).sum() / energy) for lag in range(12, 41))
    bg_rows = f[:26].mean(axis=1)
    banding = float(np.std(bg_rows - np.polyval(np.polyfit(np.arange(26), bg_rows, 1), np.arange(26))))
    lumen_len = np.zeros(w)
    wall_len = np.zeros(w)
    wall_val = np.full(w, np.nan)
    for x in range(w):
        col = f[:, x]
        bright = np.nonzero(col > LUMEN_MIN)[0]
        if bright.size == 0:
            continue
        # largest contiguous run of lumen-bright pixels
        splits = np.split(bright, np.nonzero(np.diff(bright) > 1)[0] + 1)
        run = max(splits, key=len)
        if len(run) < 3:
            continue
        top, bot = int(run[0]), int(run[-1])
        up = dn = 0
        y = top - 1
        while y >= 0 and WALL_MIN < col[y] <= LUMEN_MIN:
            up += 1
            y -= 1
        y = bot + 1
        while y < h and WALL_MIN < col[y] <= LUMEN_MIN:
            dn += 1
            y += 1
        lumen_len[x], wall_len[x] = len(run), (up + dn) / 2.0
        ring = np.concatenate([col[max(0, top - up) : top], col[bot + 1 : bot + 1 + dn]])
        if ring.size:
            wall_val[x] = float(ring.mean())
    valid = lumen_len >= 3
    n_valid = int(valid.sum())
    bowel_found = n_valid >= 40
    zero = ImageMeasures(0, 0, 0, 0, 0, 0, ghost, banding, 1.0, False)
    if not bowel_found:
        return zero
    xs = np.nonzero(valid)[0]
    lumen_mm = _smooth(lumen_len[xs] * spacing_mm)
    wall_mm_col = _smooth(wall_len[xs] * spacing_mm)
    wall = float(np.max(wall_mm_col))
    i_min = int(np.argmin(lumen_mm))
    left = lumen_mm[: max(1, i_min - 5)]
    upstream = float(np.max(left)) if left.size else float(np.max(lumen_mm))
    thick_cols = xs[wall_mm_col >= max(0.8 * wall, 1e-6)]
    vals = wall_val[thick_cols]
    wall_intensity = float(np.nanmean(vals)) if np.isfinite(vals).any() else WALL_BASE
    oedema = float(np.clip((wall_intensity - WALL_BASE) / WALL_OEDEMA_RANGE, 0.0, 1.0))
    # --- quality scores ---
    span = np.arange(xs[0], xs[-1] + 1)
    dropout_gap = float(1.0 - valid[span].mean())
    prof = lumen_mm - lumen_mm.mean()
    spec = np.abs(np.fft.rfft(prof * np.hanning(prof.size))) * 2 / max(1, prof.size) * 2
    freqs = np.fft.rfftfreq(prof.size, d=1.0)  # cycles per valid column (valid cols are contiguous here)
    band = (freqs >= 1 / _PERIOD_BAND[1]) & (freqs <= 1 / _PERIOD_BAND[0])
    colon_amp = float(spec[band].max()) if band.any() and prof.size >= 60 else 0.0
    return ImageMeasures(
        wall,
        float(lumen_mm.min()),
        upstream,
        oedema,
        float(lumen_mm.mean()),
        colon_amp,
        ghost,
        banding,
        dropout_gap,
        True,
    )
