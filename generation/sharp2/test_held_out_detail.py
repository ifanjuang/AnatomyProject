import json

import numpy as np
import pytest
from PIL import Image

from held_out_detail import evaluate


def test_common_support_and_isolated_changes(tmp_path):
    assets = "camera geo-base geo-refined rgb-base rgb-baked source holdout".split()
    for name in assets:
        (tmp_path / name).write_text(name)

    reference = np.full((5, 5, 4), 110, np.uint8)
    reference[..., 3] = 0
    reference[1:4, 1:4, 3] = 255
    a = reference.copy()
    a[..., :3] = 90
    a[1, 1, 3] = 0
    b = a.copy()
    b[..., :3] = 105
    c = reference.copy()
    c[..., :3] = 105
    settings = dict(schema="sharp2.held_out_detail/1", reference_rgba="ref.png",
                    reference_camera="camera", reserved_capture="holdout", variants={})
    Image.fromarray(reference).save(tmp_path / "ref.png")
    for label, image, geometry, appearance in (
        ("A", a, "geo-base", "rgb-base"), ("B", b, "geo-base", "rgb-baked"), ("C", c, "geo-refined", "rgb-baked")
    ):
        Image.fromarray(image).save(tmp_path / f"{label}.png")
        settings["variants"][label] = dict(rgba=f"{label}.png", camera="camera", geometry=geometry,
                                           appearance=appearance, splat_count=123, sources=["source"])
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(settings))
    result = evaluate(manifest)["regions"]["full"]
    assert result["common_rgb_pixels"] == 8
    assert result["variants"]["A"]["silhouette_iou"] == result["variants"]["B"]["silhouette_iou"] == 8/9
    assert result["variants"]["C"]["silhouette_iou"] == 1
    assert [r["rgb_mae_255"] for r in result["variants"].values()] == [20, 5, 5]

    (tmp_path / "copied-capture").write_bytes((tmp_path / "holdout").read_bytes())
    settings["variants"]["C"]["sources"] = ["copied-capture"]
    manifest.write_text(json.dumps(settings))
    with pytest.raises(ValueError, match="exclude"):
        evaluate(manifest)
