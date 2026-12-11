"""Opt-in NeDO GPU reference runner; no imports from NeDO until run().
Initial scope: contact-free displacement-controlled tetrahedral experiments.
Never use these rollouts directly as runtime .sphys assets.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import numpy as np
from nedo_case import load_case, material_parameters
from mesh_qualification import qualify_deformation

REVISION = "ef77a7c9738d705e24c7d5644e4ef968ea6f485a"


def digest(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def require_checkout(root):
    root = Path(root).resolve()
    def git(*args):
        return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()
    if git("rev-parse", "HEAD") != REVISION or git("status", "--porcelain", "--untracked-files=no"):
        raise ValueError("Require clean pinned NeDO source revision")
    if not (root / "nedo" / "model.py").is_file():
        raise ValueError("Not a NeDO checkout")
    return root


def run(case_path, upstream, weights, expected_sha, out, iterations=30):
    if type(iterations) is not int or iterations < 1:
        raise ValueError("Invalid iteration count")
    case = load_case(case_path)
    root = require_checkout(upstream)
    weights = Path(weights).resolve()
    sha = digest(weights)
    if sha != expected_sha.lower():
        raise ValueError("Checkpoint SHA256 mismatch")
    sys.path.insert(0, str(root))
    import torch
    import warp
    import nedo.model as nm
    from nedo.config import PhysicsConfig, SolverConfig, TetMaterial, load_checkpoint, inference_weights
    from nedo.nn.network import LearnedOptimizer
    from nedo.solver.solver import Solver
    from nedo.state import State, Control
    if not Path(nm.__file__).resolve().is_relative_to(root):
        raise RuntimeError("Unexpected NeDO module path")
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA required")
    device = torch.device("cuda")
    def tensor(x, dtype=torch.float32):
        t = torch.as_tensor(x, dtype=dtype, device=device).contiguous()
        if dtype == torch.float32 and not bool(torch.isfinite(t).all()):
            raise ValueError("Unrepresentable float32 input")
        return t
    weights_data = inference_weights(load_checkpoint(weights))
    network = LearnedOptimizer(**weights_data["config"]["network"]).to(device).eval()
    network.load_state_dict(weights_data["network"])
    base, scale = material_parameters(case)
    # No contacts in this first controlled case. Explicit non-graph path
    # avoids confusing eager correctness with optimized production timing.
    physics = PhysicsConfig(dt=case["dt"], gravity=0., body_contact_stiffness=0.,
                            cloth_contact_stiffness=0., damping_rate=0.)
    config = SolverConfig(iterations=iterations, cuda_graph=False, dat=False,
                          reuse_contacts=False)
    rest = tensor(case["rest"])
    tets = tensor(case["tets"], torch.long)
    model = nm.TetModelBuilder(rest, tets, pinned=tensor(case["pinned"], torch.bool),
                              tet_density=tensor(case["density"]),
                              tet_stiffness_scale=tensor(scale)).build(
        TetMaterial(young_modulus=base, poisson_ratio=case["poisson"]), physics,
        filter_rings=config.filter_rings)
    if not torch.equal(model.tets, tets) or not torch.equal(model.rest, rest):
        raise RuntimeError("Mechanical indices changed")
    empty = torch.empty((0, 3), dtype=torch.float32, device=device)
    solver = Solver(model, network, torch.empty((0, 3), dtype=torch.long, device=device),
                    config=config, prescribe_pins=False)
    state = State(tensor(case["initial"]), tensor(case["velocity"]))
    pins = tensor(case["pin_targets"])
    frames = [state.positions.cpu().numpy().copy()]
    timings = []
    diagnostics = []
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    torch.cuda.reset_peak_memory_stats(device)
    accepted = True
    failure = None
    try:
        for i in range(1, len(pins)):
            torch.cuda.synchronize(device)
            start = time.perf_counter()
            solver.step(state, Control(empty, empty, pins[i]), compute_energy=False)
            torch.cuda.synchronize(device)
            timings.append(time.perf_counter()-start)
            y = state.positions.cpu().numpy().copy()
            if state.frame != i:
                raise RuntimeError("Unexpected solver step")
            if not np.isfinite(y).all():
                raise RuntimeError("Nonfinite node positions")
            frames.append(y)
            report = qualify_deformation(case["rest"], y, case["tets"], case["regions"])
            pin_error = float(np.linalg.norm(y[case["pinned"]]-case["pin_targets"][i], axis=1).max())
            report.update(step=i, max_pin_error_m=pin_error)
            diagnostics.append(report)
            if not report["accepted"] or pin_error > 1e-6:
                accepted = False
                failure = "deformation or pin gate"
                break
    except Exception as e:
        accepted = False
        failure = f"{type(e).__name__}: {e}"
    result = dict(schema="gs.nedo_rollout.v1", revision=REVISION, checkpoint_sha256=sha,
                  case_sha256=digest(case_path), torch=str(torch.__version__),
                  warp=str(warp.__version__), torch_cuda=torch.version.cuda,
                  gpu=torch.cuda.get_device_name(device), dt=case["dt"], iterations=iterations,
                  contact=False, cuda_graph=False, accepted=accepted,
                  steps=len(frames)-1, requested_steps=len(pins)-1, failure=failure,
                  solver_step_seconds=timings,
                  peak_allocated_bytes=torch.cuda.max_memory_allocated(device),
                  peak_reserved_bytes=torch.cuda.max_memory_reserved(device),
                  diagnostics=diagnostics, runtime_cache=False)
    np.savez(out/"mechanical_rollout.npz", positions=np.stack(frames), tets=case["tets"],
             regions=case["regions"], times=np.arange(len(frames))*case["dt"])
    result["rollout_sha256"] = digest(out/"mechanical_rollout.npz")
    (out/"report.json").write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("case", type=Path)
    p.add_argument("--upstream", required=True, type=Path)
    p.add_argument("--weights", required=True, type=Path)
    p.add_argument("--sha256", required=True)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--iterations", type=int, default=30)
    a = p.parse_args()
    result = run(a.case, a.upstream, a.weights, a.sha256, a.out, a.iterations)
    print(json.dumps({k:v for k,v in result.items() if k != "diagnostics"}, allow_nan=False))
    sys.exit(0 if result["accepted"] else 1)
