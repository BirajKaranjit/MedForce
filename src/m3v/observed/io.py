"""Reading and writing observed directories (``bundle.json`` + ``images/*.png``)."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from pathlib import Path

from m3v.observed.guard import BUNDLE_FILENAME, IMAGES_DIRNAME, assert_clean_observed_dir
from m3v.observed.schema import ObservedBundle


def write_observed_dir(bundle: ObservedBundle, root: Path, images: Mapping[str, bytes] | None = None) -> None:
    """Write ``bundle`` (and optional PNG bytes keyed by filename) under ``root``.

    Raises:
        ValueError: if image bytes do not match the images listed in the bundle.
    """
    image_bytes = dict(images or {})
    listed = {i.filename for i in bundle.images}
    if set(image_bytes) != listed:
        raise ValueError(f"image bytes {sorted(image_bytes)} do not match bundle images {sorted(listed)}")
    root.mkdir(parents=True, exist_ok=True)
    (root / BUNDLE_FILENAME).write_text(
        json.dumps(json.loads(bundle.canonical_json()), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    if image_bytes:
        (root / IMAGES_DIRNAME).mkdir(exist_ok=True)
        for name, data in image_bytes.items():
            (root / IMAGES_DIRNAME / name).write_bytes(data)


def load_observed_dir(root: Path, canaries: Iterable[str] = ()) -> ObservedBundle:
    """Load and validate an observed directory after the leakage guard passes.

    Raises:
        LeakageError: if the directory contains anything beyond permitted observations.
        pydantic.ValidationError: if ``bundle.json`` does not match ``observed.v1``.
        FileNotFoundError: if a listed image file is missing.
    """
    assert_clean_observed_dir(root, canaries)
    bundle = ObservedBundle.model_validate_json((root / BUNDLE_FILENAME).read_text("utf-8"))
    for image in bundle.images:
        if not (root / IMAGES_DIRNAME / image.filename).is_file():
            raise FileNotFoundError(f"image file missing: {IMAGES_DIRNAME}/{image.filename}")
    return bundle
