from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from m3v.checker.image_features import measure_image
from m3v.config.params import load_preset, preset_values
from m3v.observed.png import decode_png, encode_png
from m3v.views.image.render import ArtefactSpec, ImageSpec, render_image, spec_from_state

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def v() -> dict[str, float]:
    return preset_values(load_preset(ROOT / "configs" / "patients" / "crohn_ileal_default.yaml"))


def test_wall_follows_mapping(v: dict[str, float]) -> None:
    lo, hi = spec_from_state(v, 0.1, 0.1), spec_from_state(v, 0.8, 0.1)
    assert hi.wall_mm - lo.wall_mm == pytest.approx(0.7 * v["views.wall_gain_activity_mm"])
    assert spec_from_state(v, 0.1, 0.5).wall_mm > lo.wall_mm  # fibrosis also thickens the wall


def test_lumen_narrows_with_fibrosis(v: dict[str, float]) -> None:
    assert spec_from_state(v, 0.2, 0.6).lumen_min_mm < spec_from_state(v, 0.2, 0.1).lumen_min_mm - 3


def test_dilatation_needs_fibrosis(v: dict[str, float]) -> None:
    assert spec_from_state(v, 0.9, 0.05).upstream_mm < 13.5 and spec_from_state(v, 0.1, 0.7).upstream_mm > 17


def test_ulcers_need_activity(v: dict[str, float]) -> None:
    assert spec_from_state(v, 0.3, 0.1).ulcers == 0 and spec_from_state(v, 0.9, 0.1).ulcers >= 4


def test_render_is_deterministic(v: dict[str, float]) -> None:
    s = spec_from_state(v, 0.5, 0.2)
    a, b = (
        render_image(s, v, np.random.default_rng(1)),
        render_image(s, v, np.random.default_rng(1)),
    )
    assert a.shape == (96, 192) and np.array_equal(a, b)
    assert not np.array_equal(a, render_image(s, v, np.random.default_rng(2)))


def test_png_roundtrip_has_no_metadata_chunks(v: dict[str, float]) -> None:
    img = render_image(spec_from_state(v, 0.5, 0.2), v, np.random.default_rng(1))
    raw = encode_png(img)
    assert np.array_equal(decode_png(raw), img)
    for chunk in (b"tEXt", b"iTXt", b"zTXt", b"eXIf"):
        assert chunk not in raw


def test_measurements_recover_the_drawn_features(v: dict[str, float]) -> None:
    rng = np.random.default_rng(3)
    for _ in range(25):
        m, f = float(rng.uniform(0.05, 0.9)), float(rng.uniform(0.0, 0.6))
        spec = spec_from_state(v, m, f)
        got = measure_image(render_image(spec, v, rng), v["views.pixel_spacing_mm"])
        assert got.bowel_found
        assert abs(got.wall_mm - spec.wall_mm) < 1.2
        assert abs(got.oedema - spec.oedema) < 0.25
        assert abs(got.lumen_min_mm - spec.lumen_min_mm) < 2.0


def test_artefacts_and_wrong_region_have_separable_scores(v: dict[str, float]) -> None:
    base = spec_from_state(v, 0.5, 0.2)
    rng = np.random.default_rng(4)
    clean = measure_image(render_image(base, v, rng), 0.8)
    assert clean.ghost_corr < 0.03 and clean.banding_std < 0.004 and clean.dropout_gap < 0.02 and clean.colon_amp_mm < 1.0

    def with_art(kind: str, sev: float):  # type: ignore[no-untyped-def]
        s = ImageSpec(
            base.wall_mm,
            base.lumen_min_mm,
            base.upstream_mm,
            base.oedema,
            base.ulcers,
            "ileum",
            ArtefactSpec(kind, sev),
        )  # type: ignore[arg-type]
        return measure_image(render_image(s, v, rng), 0.8)

    assert with_art("ghost", 0.5).ghost_corr > 0.1 and not with_art("ghost", 0.5).bowel_found
    assert with_art("dropout", 0.5).dropout_gap > 0.1
    assert with_art("banding", 0.5).banding_std > 0.01
    colon = measure_image(render_image(ImageSpec(3, 12, 12, 0, 0, "colon"), v, rng), 0.8)
    assert colon.colon_amp_mm > 1.5 and colon.mean_lumen_mm > 14
