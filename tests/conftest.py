"""Shared fixtures: a small valid observed bundle, PNG builder and run-directory builder."""

from __future__ import annotations

import json
import struct
import zlib
from collections.abc import Callable, Iterable
from datetime import date
from pathlib import Path

import pytest

from m3v.observed.io import write_observed_dir
from m3v.observed.schema import ImageStudy, LabResult, LetterDoc, ObservedBundle, Visit
from m3v.observed.vocab import Analyte

_SIG = b"\x89PNG\r\n\x1a\n"


def _chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def build_png(extra_chunks: Iterable[tuple[bytes, bytes]] = ()) -> bytes:
    """A valid 1x1 grayscale PNG, optionally with extra ancillary chunks (e.g. tEXt)."""
    header = struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0)
    body = b"".join(_chunk(k, d) for k, d in extra_chunks)
    return _SIG + _chunk(b"IHDR", header) + body + _chunk(b"IDAT", zlib.compress(b"\x00\x00")) + _chunk(b"IEND", b"")


LETTER_1 = (
    "Dear Dr Smith,\n"
    "Thank you for seeing Mr J. Patel on 12 Mar. 2025. His CRP was 1.8 mg/L and albumin 38 g/L.\n"
    "MRE shows no active ileal inflammation. Plan: continue adalimumab."
)
LETTER_2 = "Dear Dr Smith,\nCRP is now 12 mg/L. I would like to repeat bloods in 4 weeks."


def realistic_png() -> bytes:
    """A 192x96 schematic image rendered by the real view generator (fixed seed)."""
    from pathlib import Path

    import numpy as np

    from m3v.config.params import load_preset, preset_values
    from m3v.observed.png import encode_png
    from m3v.views.image.render import render_image, spec_from_state

    v = preset_values(load_preset(Path(__file__).resolve().parents[1] / "configs" / "patients" / "crohn_ileal_default.yaml"))
    return encode_png(render_image(spec_from_state(v, 0.4, 0.2), v, np.random.default_rng(5)))


@pytest.fixture
def make_png() -> Callable[..., bytes]:
    """PNG builder; with no extra chunks it returns a realistic 192x96 image."""

    def _make(extra_chunks: Iterable[tuple[bytes, bytes]] = ()) -> bytes:
        extra = list(extra_chunks)
        if not extra:
            return realistic_png()
        base = realistic_png()
        idat = base.index(b"IDAT") - 4
        return base[:idat] + b"".join(_chunk(k, d) for k, d in extra) + base[idat:]

    return _make


@pytest.fixture
def sample_bundle() -> ObservedBundle:
    return ObservedBundle(
        patient_pseudo_id="P0001",
        visits=(
            Visit(visit_id="P0001-V01", visit_date=date(2025, 3, 12)),
            Visit(visit_id="P0001-V02", visit_date=date(2025, 7, 9)),
            Visit(visit_id="P0001-V03", visit_date=date(2025, 11, 5)),
        ),
        labs=(
            LabResult(
                result_id="P0001-V01-crp",
                visit_id="P0001-V01",
                analyte=Analyte.CRP,
                value=1.8,
                unit="mg/L",
                lab_id="LAB-A",
                collected_on=date(2025, 3, 12),
                reported_on=date(2025, 3, 13),
            ),
            LabResult(
                result_id="P0001-V01-alb",
                visit_id="P0001-V01",
                analyte=Analyte.ALBUMIN,
                value=38.0,
                unit="g/L",
                lab_id="LAB-A",
                collected_on=date(2025, 3, 12),
                reported_on=date(2025, 3, 13),
            ),
            LabResult(
                result_id="P0001-V02-crp",
                visit_id="P0001-V02",
                analyte=Analyte.CRP,
                value=12.0,
                unit="mg/L",
                lab_id="LAB-A",
                collected_on=date(2025, 7, 9),
                reported_on=date(2025, 7, 10),
            ),
        ),
        images=(
            ImageStudy(
                image_id="P0001-V01-img",
                visit_id="P0001-V01",
                acquired_on=date(2025, 3, 10),
                filename="P0001-V01-img.png",
                sequence_label="schematic-coronal",
                pixel_spacing_mm=0.8,
                width_px=1,
                height_px=1,
            ),
        ),
        letters=(
            LetterDoc(
                letter_id="L-P0001-V01",
                visit_id="P0001-V01",
                written_on=date(2025, 3, 12),
                text=LETTER_1,
            ),
            LetterDoc(
                letter_id="L-P0001-V02",
                visit_id="P0001-V02",
                written_on=date(2025, 7, 9),
                text=LETTER_2,
            ),
        ),
    )


@pytest.fixture
def write_run(
    make_png: Callable[..., bytes],
) -> Callable[[ObservedBundle, Path, str], Path]:
    """Create ``run/observed`` plus hidden ``run/truth`` and ``run/faults`` directories.

    ``variant`` changes ONLY the hidden files (latent values, fault labels, a canary string),
    never the observations.
    """

    def _write(bundle: ObservedBundle, run: Path, variant: str) -> Path:
        write_observed_dir(bundle, run / "observed", {"P0001-V01-img.png": make_png()})
        (run / "truth").mkdir(parents=True, exist_ok=True)
        (run / "faults").mkdir(parents=True, exist_ok=True)
        (run / "truth" / "latent.json").write_text(
            json.dumps({"activity_a": 0.1 if variant == "A" else 0.9, "canary": f"CANARY-{variant}"})
        )
        (run / "faults" / "manifest.json").write_text(
            json.dumps({"fault_type": "lab_shift" if variant == "A" else "none", "seed": variant})
        )
        return run / "observed"

    return _write
