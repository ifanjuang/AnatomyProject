"""Lightweight boundary between Sharp2 preparation and Splatviewer_VR playback."""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import subprocess
import math
import os

VIEW_EXTENSIONS = {'.ply', '.spz', '.spx', '.sog'}
IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.tif', '.tiff', '.bmp', '.webp', '.heic'}
VIDEO_EXTENSIONS = {'.mp4', '.mov', '.mkv', '.avi', '.webm', '.m4v'}

@dataclass(frozen=True)
class Selection:
    path: Path
    label: str
    warning: str = ''
    sequence_count: int = 1
    asset_folder: Path | None = None
    asset_frames: tuple[Path, ...] = ()


def _digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def _json(path, limit=8*1024*1024):
    if path.stat().st_size > limit:
        raise ValueError('JSON document too large')
    return json.loads(path.read_text(encoding='utf-8-sig'))


def _view_file(path):
    path = Path(path).resolve(strict=True)
    if not path.is_file() or path.suffix.lower() not in VIEW_EXTENSIONS or not path.stat().st_size:
        raise ValueError('Expected a nonempty PLY, SPZ, SPX or SOG file')
    return path


def _folder_asset(folder, expected=None):
    """Use the same metadata/order rules as the existing UE folder reader.

    Never turn alternate outputs into animation frames or follow linked frames.
    """
    from viewer_exchange import shared_modules
    asset = shared_modules()[0].inspect_asset(folder)
    for p in (asset.root/'asset.json',asset.appearance,asset.physics,asset.preview):
        if p is not None and p.is_symlink():
            raise ValueError('Unsafe asset sidecar symlink')
    if any(p.is_symlink() or not p.stat().st_size or not p.resolve().is_relative_to(asset.root) for p in asset.frames):
        raise ValueError('Unsafe or empty PLY frame in asset folder')
    if expected is not None and asset.frames != tuple(expected):
        raise ValueError('Unexpected PLY members in asset folder')
    return asset


def resolve_result(source, prefer_refined=True):
    """Use accepted, hash-bound topology output, or visibly fall back to original.

    This is a playback selector, not a geometry qualification or ID importer.
    Existing PLY and other format validation remains the viewer's responsibility.
    """
    original = Path(source).expanduser()
    if original.name.endswith('.asset.json') and original.is_symlink():
        raise ValueError('Unsafe asset manifest symlink')
    path = original.resolve(strict=True)
    if path.is_file():
        if path.name.endswith('.asset.json'):
            # Full producer-side validation, before handing only the PLY to the legacy viewer.
            from vr_asset import validate
            m = validate(path)
            return Selection(_view_file(path.parent / m['geometry']['file']), 'Verified asset geometry (static playback)')
        return Selection(_view_file(path), 'Existing splat')
    job = path
    if not job.is_dir():
        raise ValueError('Expected a file or output folder')
    folder = job/'PLY' if (job/'PLY').is_dir() else job
    files = sorted((p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in VIEW_EXTENSIONS), key=lambda p:p.name.casefold())
    if not files:
        raise ValueError('No splat outputs found')
    base = _view_file(files[0])
    if not base.is_relative_to(folder.resolve()):
        raise ValueError('Splat escapes selected folder')
    pure_ply = all(p.suffix.lower() == '.ply' for p in files)
    asset = _folder_asset(folder) if pure_ply else None
    if asset is not None:
        base = _view_file(asset.frames[0])
    asset_folder = asset.root if asset is not None else None
    asset_frames = asset.frames if asset is not None else ()
    if len(files) > 1:
        if asset is not None:
            return Selection(base, 'PLY sequence', 'Timed UE playback requires a patched async build.', len(asset.frames), asset.root, asset.frames)
        return Selection(base, 'Sequence — first frame', 'Mixed formats: select an explicit PLY or a dedicated PLY folder for UE.', len(files))
    report = job/'topology_refinement.json'
    if not prefer_refined or not report.is_file():
        return Selection(base, 'Original reconstruction', asset_folder=asset_folder, asset_frames=asset_frames)
    try:
        r = _json(report)
        if r['status'] != 'accepted':
            return Selection(base, 'Original reconstruction', 'Refinement not accepted; original retained.', asset_folder=asset_folder, asset_frames=asset_frames)
        candidate = _view_file(r['output'])
        if candidate.suffix.lower() != '.ply' or candidate == base or not candidate.is_relative_to((job/'refinement').resolve()):
            raise ValueError('Candidate outside its refinement directory')
        if Path(r['source']).resolve() != base or _digest(base) != r['source_sha256'] or _digest(candidate) != r['output_sha256']:
            raise ValueError('Candidate or source digest mismatch')
        # Only pass a folder if the verified candidate is its only PLY.
        try:
            target = _folder_asset(candidate.parent, (candidate,))
            if target.source_scale != 1:
                raise ValueError('Verified candidate cannot inherit a secondary scale')
            target_folder = target.root
        except (OSError, ValueError, TypeError, KeyError):
            target_folder = None
        return Selection(candidate, 'Accepted Enhanced refinement', asset_folder=target_folder, asset_frames=(candidate,) if target_folder else ())
    except (OSError, ValueError, TypeError, KeyError) as e:
        return Selection(base, 'Original reconstruction', 'Refinement unavailable: '+str(e), asset_folder=asset_folder, asset_frames=asset_frames)


def prepare_command(root, source, quality='enhanced', model='l', max_mp=4, focal=0,
                    focal_unit='px', sensor_width_mm=None, metric_scale=1, topology='off', output_root=None, step=1):
    from worker_runtime import worker_python
    root=Path(root).resolve()
    source=Path(source).expanduser().resolve(strict=True)
    image=source.is_file() and source.suffix.lower() in IMAGE_EXTENSIONS
    video=source.is_file() and source.suffix.lower() in VIDEO_EXTENSIONS
    sequence=source.is_dir() and any(p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS for p in source.iterdir())
    if not (image or video or sequence):
        raise ValueError('Select a supported photograph, video or image sequence folder')
    if type(step) is not int or step<1 or (image and step!=1):
        raise ValueError('Frame step must be positive (1 for a photograph)')
    if quality not in {'original','enhanced','direct'} or model not in {'s','b','l','h'}:
        raise ValueError('Unsupported reconstruction option')
    if not all(math.isfinite(float(x)) for x in (max_mp,focal,metric_scale)) or float(max_mp)<0 or float(focal)<0 or float(metric_scale)<=0:
        raise ValueError('Invalid resolution, focal length or scale')
    if focal_unit not in {'px','mm35','mm','hfov','vfov','dfov'} or topology not in {'off','gradient','lm'}:
        raise ValueError('Invalid camera or topology option')
    if focal_unit in {'hfov','vfov','dfov'} and float(focal)>=180:
        raise ValueError('Field of view must be below 180 degrees')
    if focal_unit=='mm' and float(focal)>0 and (sensor_width_mm is None or not math.isfinite(float(sensor_width_mm)) or float(sensor_width_mm)<=0):
        raise ValueError('Physical focal length needs a positive sensor width')
    if topology!='off' and (quality!='enhanced' or not image):
        raise ValueError('Topology refinement currently requires an Enhanced photograph')
    python = worker_python(root)
    if not python.is_file():
        raise FileNotFoundError('Worker not installed; run setup.ps1')
    args=[str(python),'-u',str(root/'engine.py'),str(source),'--quality',quality,'--model',model,
          '--formats','PLY' if quality=='original' else 'PLY,NPZ','--max-mp',str(max_mp),
          '--focal',str(focal),'--focal-unit',focal_unit,'--metric-scale',str(metric_scale)]
    if output_root:
        out=Path(output_root).expanduser().resolve()
        if out.exists() and not out.is_dir():raise ValueError('Output root must be a directory')
        args+=['--output',str(out)]
    if not image:args+=['--step',str(step)]
    if focal_unit=='mm' and float(focal)>0:
        args+=['--sensor-width-mm',str(sensor_width_mm)]
    if topology!='off':
        args+=['--enhanced-topology','--topology-geometry-solver',topology]
    return args


def viewer_command(selection, executable, mode, backend="unity"):
    if mode not in {'desktop','vr'}:
        raise ValueError('Select Desktop or VR')
    exe=Path(executable).expanduser().resolve(strict=True)
    if not exe.is_file() or exe.suffix.lower()!='.exe':
        raise ValueError('Select a Windows viewer executable')
    if backend == 'unreal':
        ply = _view_file(selection.path)
        if ply.suffix.lower() != '.ply':
            raise ValueError('The current Unreal Guwinston backend accepts PLY only')
        if any(c in str(ply) for c in ('"', '\r', '\n')):
            raise ValueError('Unsupported Unreal PLY path characters')
        # SplatLabGameMode uses -vr/-desktop and FParse::Value("Splat=").
        # -nohmd explicitly disables the HMD for Desktop even when attached.
        return [str(exe), '-Splat='+str(ply), '-d3d12', '-sm6',
                *(['-vr'] if mode == 'vr' else ['-desktop', '-nohmd'])]
    if backend != 'unity':
        raise ValueError('Select Unity or Unreal')
    # A legacy OpenXR build is not a guaranteed desktop build, even with no headset.
    marker=exe.parent/'stablesplat-viewer-mode.json'
    if marker.is_file():
        m=_json(marker,4096)
        if m != {'schema':1,'mode':mode,'xr_init_on_start':mode=='vr','executable':exe.name}:
            raise ValueError('Incompatible viewer build mode')
    elif mode=='desktop':
        raise ValueError('Desktop build required (missing mode manifest)')
    return [str(exe),str(_view_file(selection.path))]


def unreal_windows_commandline(args):
    """Quote the value after '=' for UE FParse, not the whole option."""
    if len(args) < 3 or not args[1].startswith('-Splat='):
        raise ValueError('Invalid Unreal launch arguments')
    path = args[1][len('-Splat='):]
    if not path or any(c in path for c in ('"', '\r', '\n')):
        raise ValueError('Invalid Unreal splat path')
    return subprocess.list2cmdline([args[0]]) + ' -Splat="' + path + '" ' + subprocess.list2cmdline(args[2:])


def launch_viewer(selection, executable, mode, backend='unity', *, async_ply=False):
    if type(async_ply) is not bool:
        raise ValueError('async_ply must be boolean')
    if backend == 'unreal' and selection.asset_folder is not None:
        from viewer_exchange import shared_modules
        asset = _folder_asset(selection.asset_folder, selection.asset_frames or None)
        if asset.frames[0] != selection.path or len(asset.frames) != selection.sequence_count:
            raise ValueError('Asset folder changed; select it again')
        # Same authoritative launcher as the LichtFeld panel; no duplicate command builder.
        return shared_modules()[1].launch_viewer(executable, asset.root, mode=mode, async_ply=async_ply)
    if async_ply:
        raise ValueError('Async PLY requires an Unreal PLY asset folder; select the folder instead of an individual file')
    if backend == 'unreal' and selection.sequence_count > 1:
        raise ValueError('Select a dedicated PLY folder for Unreal sequence playback')
    args=viewer_command(selection,executable,mode,backend)
    if backend == 'unreal' and os.name == 'nt':
        return subprocess.Popen(unreal_windows_commandline(args), executable=args[0],
                                cwd=str(Path(args[0]).parent), shell=False)
    return subprocess.Popen(args,cwd=str(Path(args[0]).parent),shell=False)
