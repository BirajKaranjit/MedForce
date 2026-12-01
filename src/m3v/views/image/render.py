"""Deterministic procedural drawing of a schematic coronal T2-like ileal image.

Feature-to-state mapping (ledger R-IMG-*; coefficients in the preset)::

    wall_mm      = w0 + a * m_img + b * F
    lumen_min_mm = L0 - c * F - d * m_img
    upstream_mm  = L0 + D * sigmoid(k * (F - F0))
    oedema       = m_img           (brightens the wall)
    ulcers       = round(max * (m_img - thr) / (1 - thr))   dark notches
    m_img = first-order lag of A with time constant tau_img

This is a schematic, not an MRI simulator. Artefacts and the wrong-region scan are applied
after the clean image is drawn, so they are explicit, parameterised faults.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from m3v.sim.dynamics import Values

W, H = 192, 96
XC = 104  # centre of the diseased segment (pixels)


@dataclass(frozen=True)
class ArtefactSpec:
    """An image artefact: ``ghost`` (phase-encode copy), ``dropout`` (signal void), ``banding``."""

    kind: Literal["ghost", "dropout", "banding"]
    severity: float  # 0.3 (mild) .. 1.0 (severe)


@dataclass(frozen=True)
class ImageSpec:
    """Clean features to draw. ``region`` 'colon' is the wrong-anatomy scan."""

    wall_mm: float
    lumen_min_mm: float
    upstream_mm: float
    oedema: float
    ulcers: int
    region: Literal["ileum", "colon"] = "ileum"
    artefact: ArtefactSpec | None = None


def spec_from_state(v: Values, m_img: float, f: float) -> ImageSpec:
    """Map the (lagged) activity ``m_img`` and fibrosis ``f`` to image features."""
    sig = 1.0 / (1.0 + math.exp(-v["views.dilatation_k"] * (f - v["views.dilatation_f0"])))
    thr = v["views.ulcer_activity_threshold"]
    ulcers = 0
    if m_img > thr:
        ulcers = int(round(v["views.ulcer_max_count"] * (m_img - thr) / (1.0 - thr)))
    return ImageSpec(
        wall_mm=v["views.wall_normal_mm"] + v["views.wall_gain_activity_mm"] * m_img + v["views.wall_gain_fibrosis_mm"] * f,
        lumen_min_mm=max(
            1.5,
            v["views.lumen_normal_mm"] - v["views.lumen_gain_fibrosis_mm"] * f - v["views.lumen_gain_activity_mm"] * m_img,
        ),
        upstream_mm=v["views.lumen_normal_mm"] + v["views.dilatation_max_mm"] * sig,
        oedema=float(min(1.0, max(0.0, m_img))),
        ulcers=ulcers,
    )


def render_image(spec: ImageSpec, v: Values, rng: np.random.Generator) -> NDArray[np.uint8]:
    """Draw ``spec`` as a 96x192 uint8 image (deterministic given ``rng``)."""
    sp = v["views.pixel_spacing_mm"]
    x = np.arange(W)[None, :].astype(float)
    y = np.arange(H)[:, None].astype(float)
    yc = H / 2 + 3.0 * np.sin(2 * np.pi * x / W)
    if spec.region == "ileum":
        stricture = np.exp(-(((x - XC) / 9.0) ** 2))
        bump = np.exp(-(((x - XC) / 30.0) ** 2))
        upstream = np.clip((XC - 10 - x) / 35.0, 0.0, 1.0)
        l0 = v["views.lumen_normal_mm"]
        diam = l0 - (l0 - spec.lumen_min_mm) * stricture + (spec.upstream_mm - l0) * upstream
        wn = v["views.wall_normal_mm"]
        thick = wn + (spec.wall_mm - wn) * bump
    else:  # colon: wide, haustral, thin-walled
        diam = 18.0 + 5.0 * np.abs(np.sin(np.pi * x / 22.0))
        thick = np.full_like(x, 2.0)
    r, t = diam / 2.0 / sp, thick / sp
    dist = np.abs(y - yc)
    wall_val = v["views.wall_intensity_base"] + v["views.wall_intensity_oedema_gain"] * spec.oedema
    img = np.full((H, W), v["views.background_intensity"])
    img = np.where(dist <= r + t, wall_val, img)
    img = np.where(dist <= r, v["views.lumen_intensity"], img)
    if spec.region == "ileum" and spec.ulcers > 0:
        for ux in rng.integers(XC - 28, XC + 28, size=spec.ulcers):
            side = 1.0 if rng.random() < 0.5 else -1.0
            cy = float(yc[0, int(ux)] + side * r[0, int(ux)])
            mask = (x - ux) ** 2 + (y - cy) ** 2 <= 4.0
            img = np.where(mask, 0.25, img)
    img = img + rng.normal(0.0, v["views.image_noise_sd"], size=img.shape)
    art = spec.artefact
    if art is not None:
        if art.kind == "ghost":
            k = 0.5 * art.severity
            img = (1 - k) * img + k * np.roll(img, H // 3, axis=0)
        elif art.kind == "dropout":
            cx = XC - 20 + float(rng.integers(-10, 11))
            ry, rx = 14 + 10 * art.severity, 14 + 14 * art.severity
            hole = ((x - cx) / rx) ** 2 + ((y - H / 2) / ry) ** 2 <= 1.0
            img = np.where(hole, img * (1 - 0.85 * art.severity), img)
        else:
            img = img + 0.10 * art.severity * np.sin(2 * np.pi * y / 7.0)
    return np.clip(np.rint(img * 255.0), 0, 255).astype(np.uint8)
