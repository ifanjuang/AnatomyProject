"""Command line: track a saved project and export it, or open the interface."""
import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(prog="motion_tracker", description=__doc__)
    parser.add_argument("--project", type=Path, help="project JSON; without --out, opens the interface on it")
    parser.add_argument("--out", type=Path, help="new directory: run without interface")
    parser.add_argument("--pose-model", type=Path, help="MediaPipe pose .task file (optional)")
    parser.add_argument("--fixed-camera", action="store_true", help="skip camera motion compensation")
    parser.add_argument("--engines", nargs="+", help="ballottement rebond cycle amplitudes geometrie surface pose articulations courbure camera (default: all)")
    parser.add_argument("--auto-segments", action="store_true", help="use stable front/back ranges from the pose")
    parser.add_argument("--tapir", type=Path, help="BootsTAPIR PyTorch checkpoint: use it to track points")
    parser.add_argument("--sports2d", action="store_true", help="also run Sports2D (must be installed) on the video")
    parser.add_argument("--import-motion", nargs="+", type=Path, default=[],
                        help=".mot/.trc files from Sports2D or OpenCap to include in the export")
    parser.add_argument("--curvature", type=Path, help=".npz of the workshop's Courbure analysis of the same video")
    parser.add_argument("--clip", help="name of one clip of the project (default: all of them, one folder each)")
    args = parser.parse_args()
    if args.out is None:
        from .ui import launch
        return launch(args.project)
    if args.project is None:
        parser.error("--out requires --project")
    from . import engine
    project = engine.Project.load(args.project)
    if args.clip and args.clip not in [c.name for c in project.clips]:
        parser.error(f"no clip named {args.clip}")
    args.out.mkdir(parents=True, exist_ok=False)
    if args.clip or not project.clips:
        process(args, project, next((c for c in project.clips if c.name == args.clip), None), args.out)
        return 0
    failed = 0
    for i, clip in enumerate(project.clips, 1):
        folder = args.out / f"{i:02d}_{engine.file_name(clip.name)}"
        folder.mkdir()
        try:
            process(args, project, clip, folder)
        except (ValueError, RuntimeError) as error:  # one bad clip does not stop the others
            failed += 1
            print(f"{clip.name} : {error}")
    return 1 if failed else 0


def process(args, project, clip, out):
    from .engine import load_video, run
    from .engines import analyse
    from .export import payload, write_csv, write_json
    first, last = (clip.first, clip.last) if clip else (0, None)
    frames, fps, times = load_video(project.video, first=first, last=last, with_times=True)
    if clip:
        project = project.part(first, last)
    fps = project.fps or fps  # real capture rate, for the pose, the segments and the analysis
    pose = None
    if args.pose_model:
        from .body import stable_segments
        from .pose import detect, estimated_scale
        pose = detect(project.video, args.pose_model, fps, first, last)
        if not project.mm_per_px > 0:
            project.mm_per_px, project.scale_source = estimated_scale(pose), "estimee"
        if args.auto_segments and not project.segments:
            project.segments = stable_segments(pose, fps)
    result = run(project, frames, fps, compensate_camera=not args.fixed_camera, pose=pose, tapir_checkpoint=args.tapir,
                 times=times)
    if args.curvature:
        from . import relief
        relief.attach(result, relief.load(args.curvature))
    from . import external
    motion_files = list(args.import_motion)
    if args.sports2d:
        motion_files += external.run_sports2d(project.video, out / "sports2d")
    data = payload(project, result, analyse(project, result, args.engines, pose), pose,
                   external.load(motion_files), clip)
    write_json(out / "tracks.json", data)
    write_csv(out / "tracks.csv", data)


if __name__ == "__main__":
    raise SystemExit(main())
