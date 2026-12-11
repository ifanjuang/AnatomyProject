import sys,json
from pathlib import Path
from PIL import Image
from media_io import upright_frame,upright_rgb
p=Path(sys.argv[1]); out=sys.argv[2]
if p.suffix.lower() in {'.mp4','.mov','.mkv','.avi','.webm','.m4v'}:
    import av
    with av.open(str(p)) as c:
        s=c.streams.video[0]; f=next(c.decode(video=0)); im=Image.fromarray(upright_frame(f)); info=dict(width=im.width,height=im.height,focal_px=0,extra=f' | {float(s.average_rate or 0):.2f} fps | {s.frames or "unknown"} frames')
else:
    from camera import focal_metadata
    info=focal_metadata(p); info['extra']=''
    with Image.open(p) as src: im=Image.fromarray(upright_rgb(src))
im.thumbnail((640,360)); im.save(out,'PNG'); print(json.dumps(info))
