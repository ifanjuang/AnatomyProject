"""Re-encode an aligned fit on an audited local MetaHuman template for UE."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from topos_adapter import _sha, audit, read_obj


def prepare(template, fit, out, *, vertex_map=None):
    template, fit, out = Path(template), Path(fit), Path(out)
    paths = [template, fit, *([Path(vertex_map)] if vertex_map else [])]
    hashes = [_sha(path) for path in paths]
    ref, candidate = read_obj(template), read_obj(fit)
    mapping = np.load(vertex_map, allow_pickle=False) if vertex_map else None
    result = audit(ref, candidate, candidate_to_reference=mapping)
    if not result["uv_values_match"] or result["reversed_polygons"]:
        raise ValueError("Fit needs the reference corner UVs and polygon winding")
    positions = np.empty_like(ref["vertices"])
    positions[np.arange(len(positions)) if mapping is None else mapping] = candidate["vertices"]
    for face in ref["faces"]:
        points = positions[list(face)]
        if np.any(np.linalg.norm(points - np.roll(points, 1, axis=0), axis=1) == 0):
            raise ValueError("Fit has collapsed polygon edges")
    # Keep the template's vertex/UV indices, groups and face cycles. Importers
    # should compute new normals for the new positions.
    lines = []
    vertex = iter(positions)
    for line in template.read_text(encoding="utf-8-sig").splitlines():
        fields = line.split("#", 1)[0].split()
        if not fields:
            continue
        if fields[0] == "v":
            lines.append("v " + " ".join(format(x, ".17g") for x in next(vertex)))
        elif fields[0] == "f":
            lines.append("f " + " ".join("/".join(x.split("/")[:2]) for x in fields[1:]))
        elif fields[0] in ("vt", "o", "g", "s"):
            lines.append(" ".join(fields))
    if hashes != [_sha(path) for path in paths]:
        raise ValueError("An input changed during preparation")
    displacement = np.linalg.norm(positions - ref["vertices"], axis=1)
    out.mkdir(parents=True, exist_ok=False)
    obj = out / "fit-on-template.obj"
    obj.write_text("\n".join(lines) + "\n", encoding="utf-8")
    reread = read_obj(obj)
    if (reread["faces"] != ref["faces"] or not np.array_equal(reread["vertices"], positions)
            or any(not np.array_equal(a, b) for a, b in zip(reread["corner_uv"], ref["corner_uv"]))):
        raise RuntimeError("Prepared mesh failed the template round-trip")
    report = dict(schema="sharp2.metahuman_template_handoff/1", status="prepared_for_local_fit",
                  source_sha256=dict(zip(("template", "fit", "vertex_map"), hashes)),
                  output_sha256=_sha(obj), control_points=len(positions), polygons=len(ref["faces"]),
                  displacement_p95_input_units=float(np.quantile(displacement, .95)),
                  displacement_max_input_units=float(displacement.max()),
                  rig_qualified=False, anatomical_binding_qualified=False, geometry_published=False, F_ready=False)
    (out / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return report


def prepare_character(head_template, head_fit, body_template, body_fit, out, *,
                      head_vertex_map=None, body_vertex_map=None):
    """Package separately audited head and body fits for MetaHuman Mesh Fit."""
    out = Path(out)
    if out.exists():
        raise FileExistsError(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".metahuman-", dir=out.parent) as tmp:
        staging = Path(tmp) / "character"
        head = prepare(head_template, head_fit, staging / "head", vertex_map=head_vertex_map)
        body = prepare(body_template, body_fit, staging / "body", vertex_map=body_vertex_map)
        if head["source_sha256"]["template"] == body["source_sha256"]["template"]:
            raise ValueError("head and body require distinct reference templates")
        report = {
            "schema": "sharp2.metahuman_character_handoff/1",
            "status": "template_topology_audited",
            "parts": {
                name: {"mesh": f"{name}/fit-on-template.obj", "report": f"{name}/report.json",
                       "mesh_sha256": part["output_sha256"]}
                for name, part in (("head", head), ("body", body))
            },
            "neck_seam_qualified": False,
            "rig_qualified": False,
            "anatomical_binding_qualified": False,
            "geometry_published": False,
            "F_ready": False,
        }
        (staging / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        if out.exists():
            raise FileExistsError(out)
        staging.rename(out)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--template", required=True, help="Local licensed reference OBJ (head for paired export)")
    parser.add_argument("--fit", required=True, help="Already aligned corresponding OBJ (head for paired export)")
    parser.add_argument("--vertex-map", help="Audited candidate-to-template bijection as NPY")
    parser.add_argument("--body-template", help="Local licensed body reference OBJ")
    parser.add_argument("--body-fit", help="Already aligned body OBJ corresponding to its template")
    parser.add_argument("--body-vertex-map", help="Audited body candidate-to-template bijection as NPY")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if bool(args.body_template) != bool(args.body_fit) or (args.body_vertex_map and not args.body_template):
        parser.error("paired export requires both --body-template and --body-fit")
    if args.body_template:
        report = prepare_character(args.template, args.fit, args.body_template, args.body_fit, args.out,
                                   head_vertex_map=args.vertex_map, body_vertex_map=args.body_vertex_map)
    else:
        report = prepare(args.template, args.fit, args.out, vertex_map=args.vertex_map)
    print(json.dumps(report, indent=2))
