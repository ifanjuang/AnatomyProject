"""Command line: track a saved project and export it, or open the interface."""
import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(prog="motion_tracker", description=__doc__)
    parser.add_argument("--project", type=Path, nargs="+", help="project JSON, or several to queue; without --out, opens the interface on it")
    parser.add_argument("--out", type=Path, help="new directory: run without interface")
    parser.add_argument("--pose-model", type=Path, help="MediaPipe pose .task file (optional)")
    parser.add_argument("--camera", choices=("auto", "fixe", "mobile"), default="", help="overrides the choice saved in the project")
    parser.add_argument("--fixed-camera", action="store_const", const="fixe", dest="camera", help="same as --camera fixe")
    parser.add_argument("--engines", nargs="+", help="ballottement rebond cycle amplitudes geometrie surface pose articulations courbure camera (default: all)")
    parser.add_argument("--auto-segments", action="store_true", help="use stable front/back ranges from the pose")
    parser.add_argument("--tapir", type=Path, help="BootsTAPIR PyTorch checkpoint: use it to track points")
    parser.add_argument("--sports2d", action="store_true", help="also run Sports2D (must be installed) on the video")
    parser.add_argument("--import-motion", nargs="+", type=Path, default=[],
                        help=".mot/.trc files from Sports2D or OpenCap to include in the export")
    parser.add_argument("--curvature", type=Path, help=".npz of the workshop's Courbure analysis of the same video")
    parser.add_argument("--clip", help="name of one clip of the project (default: all of them, one folder each)")
    parser.add_argument("--report", type=Path, help="folder of exports: compare the takes of each subject, then stop")
    args = parser.parse_args()
    if args.report:
        from . import takes
        try:
            lines, page = takes.report(args.report)
        except ValueError as error:
            parser.error(str(error))
        for line in lines:
            print(f"{line['sujet'] or '?'} {line['geste']} {line['repere']} {line['mesure']} : {line['verdict']}")
        print(page)
        return 0
    if args.out is None:
        if args.project and len(args.project) > 1:
            parser.error("several projects require --out")
        from .ui import launch
        return launch(args.project[0] if args.project else None)
    if args.project is None:
        parser.error("--out requires --project")
    from . import batch, engine, external
    projects = [engine.Project.load(path) for path in args.project]
    if args.curvature and len({p.video for p in projects}) > 1:
        parser.error("--curvature belongs to a single video")
    settings = dict(engines=args.engines, camera=args.camera, tapir=str(args.tapir or ""),
                    pose_model=str(args.pose_model or ""), curvature=str(args.curvature or ""),
                    auto_segments=args.auto_segments, sports2d=args.sports2d, external=external.load(args.import_motion))
    tests = [t for p in projects for t in batch.tests_of(p, **settings)]
    if args.clip:
        tests = [t for t in tests if t.clip and t.clip.name == args.clip]
        if not tests:
            parser.error(f"no clip named {args.clip}")
    args.out.mkdir(parents=True, exist_ok=False)
    if len(tests) == 1 and (args.clip or tests[0].clip is None):
        batch.run(tests[0], args.out)
        return 0
    failed = batch.run_all(tests, args.out, lambda i, state: print(f"{i + 1}/{len(tests)} {tests[i].name} : {state}", flush=True))[1]
    if failed < len(tests):
        from . import takes
        takes.report(args.out)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
