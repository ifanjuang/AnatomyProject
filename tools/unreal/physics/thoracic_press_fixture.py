"""Synthetic wall-mounted soft volume and a two-speed sphere release protocol."""

import argparse
import json
from pathlib import Path

import numpy as np

from material_field import smootherstep
from nedo_case import SCHEMA, validate_case
from tissue_field import Tissue
from volume_fixture import build
from xr_hand_contact import boundary_triangles
from xr_press_case import DENSITY, DT, POISSON, RADIUS, YOUNG


GRAVITY = 9.81
DAMPING = 40.
SETTLED_FRAME = 180
LOADED_FRAME = 225
RELEASE_START = 255
OBSERVATION_STEPS = 210
RELEASE_STEPS = {"rapide": 12, "lent": 54}
DEPTH_M = .055


def make_case(cells=6, *, symmetric=False):
    """Warp the existing conforming tet fixture onto a curved lobe."""
    if type(cells) is not int or cells not in (4, 6, 8, 10):
        raise ValueError("An even supported grid resolution is required to identify the tip node")
    bulk = YOUNG / (3 * (1 - 2*POISSON))
    grid, _, elements = build(cells, cells, cells, (1., 1., 1.),
                              Tissue(YOUNG, YOUNG, bulk, DENSITY, 0., 0.))
    s, u, v = np.asarray(grid).T
    u, v = 2*u - 1, 2*v - 1
    y = u * np.sqrt(1 - v*v/2)
    z = v * np.sqrt(1 - u*u/2)
    radius_squared = y*y + z*z
    taper = 1 - .36*s*s
    rest = np.column_stack((s*(DEPTH_M - .010*radius_squared), .050*taper*y, .056*taper*z))
    tets = np.array([element.indices for element in elements])
    if symmetric:
        # Mirror connectivity about the existing Z=0 grid plane, keeping node IDs fixed.
        reflected_ids = np.arange(len(rest)).reshape((cells+1,)*3)[:, :, ::-1].ravel()
        positive = tets[np.all(v[tets] >= 0, axis=1)]
        reflected = reflected_ids[positive[:, [0, 2, 1, 3]]]
        tets = np.concatenate((positive, reflected))
    pinned = s == 0
    tip = int(np.argmax(rest[:, 0]))
    case = validate_case(dict(schema=SCHEMA, frame="right_handed_y_up_m", rest=rest, initial=rest, tets=tets,
                              pinned=pinned, pin_targets=np.repeat(rest[pinned][None], 2, axis=0),
                              velocity=np.zeros_like(rest), regions=np.zeros(len(tets), dtype=int),
                              dt=DT, young=np.full(len(tets), YOUNG), density=np.full(len(tets), DENSITY),
                              poisson=POISSON))
    return case, tip


def sphere_samples(apex, release_steps):
    """Sample a smooth approach and retreat along the outward wall normal."""
    release_end = RELEASE_START + release_steps
    frame = np.arange(release_end + OBSERVATION_STEPS + 1)
    advance = np.array([smootherstep((i - SETTLED_FRAME) / (LOADED_FRAME - SETTLED_FRAME)) for i in frame])
    retreat = np.array([smootherstep((i - RELEASE_START) / release_steps) for i in frame])
    centers = np.tile(apex, (len(frame), 1))
    centers[:, 0] += RADIUS + .004 - .010*(advance - retreat)
    return np.column_stack((frame * DT, centers))


def ue_cm(points):
    """Map the Y-up reference to the shared UE placement frame in cm."""
    return points[..., [0, 2, 1]] * [100., -100., 100.]


def export_fixture(out, cells, *, symmetric=False):
    case, tip = make_case(cells, symmetric=symmetric)
    rest, tets, pinned = (case[k] for k in ("rest", "tets", "pinned"))
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    np.savez_compressed(out / "volume.npz", **case)
    ue_rest = ue_cm(rest)
    faces = boundary_triangles(tets)
    surface_ids, surface_faces = np.unique(faces, return_inverse=True)
    with (out / "volume-ue-cm.obj").open("x", encoding="ascii") as stream:
        stream.write("# X away from wall, Z up, centimeters\no thoracic_fixture\n")
        np.savetxt(stream, ue_rest[surface_ids], fmt="v %.9g %.9g %.9g")
        np.savetxt(stream, surface_faces.reshape(-1, 3) + 1, fmt="f %d %d %d")
    np.savetxt(out / "nodes-ue-cm.csv", np.column_stack((np.arange(len(rest)), ue_rest, pinned)),
               fmt=["%d", "%.9g", "%.9g", "%.9g", "%d"], delimiter=",",
               header="node_id,x_cm,y_cm,z_cm,fixed", comments="")
    np.savetxt(out / "tetrahedres.csv", tets, fmt="%d", delimiter=",",
               header="node_0,node_1,node_2,node_3", comments="")
    for speed, steps in RELEASE_STEPS.items():
        samples = sphere_samples(rest[tip], steps)
        np.savetxt(out / f"sonde-{speed}-si.csv", samples, fmt="%.10f", delimiter=",",
                   header="time_s,x_m,y_m,z_m", comments="")
        ue_samples = np.column_stack((samples[:, 0], ue_cm(samples[:, 1:])))
        np.savetxt(out / f"sonde-{speed}-ue-cm.csv", ue_samples, fmt="%.10f", delimiter=",",
                   header="time_s,x_cm,y_cm,z_cm", comments="")
    settings = dict(schema="gs.thoracic_press_fixture.v1", kind="synthetic", cells=cells, sample_hz=round(1/DT),
                    tip_node=tip, tip_m=rest[tip].tolist(), tip_ue_cm=ue_rest[tip].tolist(),
                    fixed_nodes=int(pinned.sum()), probe_radius_m=RADIUS, gravity_m_s2=GRAVITY,
                    density_kg_m3=DENSITY, young_pa=YOUNG, poisson=POISSON, newton_damping_pa_s=DAMPING,
                    settled_frame=SETTLED_FRAME, loaded_frame=LOADED_FRAME, release_start=RELEASE_START,
                    release_end={key: RELEASE_START + steps for key, steps in RELEASE_STEPS.items()},
                    observation_steps=OBSERVATION_STEPS, chaos_flesh_verified=False)
    if symmetric:
        settings["lateral_symmetry"] = True
    (out / "fixture.json").write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    return settings


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cells", type=int, default=6)
    parser.add_argument("--symmetric", action="store_true", help="Mirror tetrahedron connectivity across the lateral midplane")
    args = parser.parse_args()
    print(json.dumps(export_fixture(args.out, args.cells, symmetric=args.symmetric), indent=2))
