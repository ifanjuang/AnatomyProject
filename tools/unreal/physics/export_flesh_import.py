"""Export the fixed-wall Newton case as ordered centimetre arrays for Unreal."""

import argparse
import json
from pathlib import Path

import numpy as np

from nedo_case import load_case
from newton_case_runner import digest
from thoracic_press_fixture import ue_cm


def export(fixture, out):
    fixture = Path(fixture)
    path = fixture / "volume.npz"
    case_digest = digest(path)
    case = load_case(path)
    settings = json.loads((fixture / "fixture.json").read_text(encoding="utf-8"))
    if settings.get("schema") != "gs.thoracic_press_fixture.v1" or settings.get("kind") != "synthetic":
        raise ValueError("Expected the synthetic thoracic press fixture")
    rest, pinned = case["rest"], case["pinned"]
    if (not np.array_equal(case["initial"], rest) or np.any(case["velocity"])
            or not np.all(case["pin_targets"] == rest[pinned]) or np.any(case["regions"] != 0)):
        raise ValueError("Expected a single region at rest with static anchors")
    if (np.any(rest[:, 0] < 0) or not np.array_equal(pinned, rest[:, 0] == 0)
            or settings["fixed_nodes"] != int(pinned.sum())):
        raise ValueError("Expected exactly the X=0 wall anchors")
    marker = settings["tip_node"]
    if (type(marker) is not int or not 0 <= marker < len(rest) or pinned[marker]
            or not np.allclose(rest[marker], settings["tip_m"], rtol=0, atol=1e-12)):
        raise ValueError("The fixture marker must identify the same free node in the volume")
    if digest(path) != case_digest:
        raise RuntimeError("Newton volume changed during export")

    payload = dict(schema="gs.flesh_fixed_wall_import.v1", frame="ue_x_forward_z_up_cm",
                   source_case_sha256=case_digest, vertices_cm=ue_cm(rest).tolist(),
                   tetrahedra=case["tets"].tolist(), fixed_indices=np.flatnonzero(pinned).tolist(), marker_index=marker)
    with Path(out).open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, allow_nan=False, separators=(",", ":"))
        stream.write("\n")
    return payload


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = export(args.fixture, args.out)
    print(f"{args.out}: {len(result['vertices_cm'])} vertices, {len(result['tetrahedra'])} tetrahedra, "
          f"{len(result['fixed_indices'])} anchors")
