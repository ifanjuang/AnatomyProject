"""CPU MiniMax pre-screening. Appearance metrics are not verified camera poses."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from PIL import Image
from media_io import upright_rgb, upright_frame


def preview(rgb):
    import cv2
    h,w=rgb.shape[:2]; scale=min(1.,960/max(h,w))
    gray=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
    return cv2.resize(gray,(max(1,round(w*scale)),max(1,round(h*scale))),interpolation=cv2.INTER_AREA)


def features(gray):
    import cv2
    return cv2.ORB_create(nfeatures=2500).detectAndCompute(gray,None)


def measure(anchor, current, anchor_features, current_features):
    import cv2
    ka,da=anchor_features; kb,db=current_features
    sharp=float(cv2.Laplacian(current,cv2.CV_64F).var())
    matches=[]
    if da is not None and db is not None and len(db)>=2:
        for pair in cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(da,db,k=2):
            if len(pair)==2 and pair[0].distance<.75*pair[1].distance: matches.append(pair[0])
    # Match count is only an appearance proxy, not overlap or geometric consistency.
    return dict(sharpness_raw=sharp,feature_matches=len(matches),match_fraction=len(matches)/max(1,len(ka)))


def analyze(anchor_path, video_path, output, stride=6, max_frames=300):
    import av
    if stride<1 or max_frames<1: raise ValueError('Positive stride and frame limit required')
    anchor_path=Path(anchor_path).resolve(); video_path=Path(video_path).resolve(); output=Path(output).resolve()
    with Image.open(anchor_path) as im: anchor=preview(upright_rgb(im))
    af=features(anchor); output.mkdir(parents=True,exist_ok=False)
    candidates=[]; truncated=False
    with av.open(str(video_path)) as container:
        for i,frame in enumerate(container.decode(video=0)):
            if i%stride: continue
            if len(candidates)>=max_frames: truncated=True; break
            rgb=upright_frame(frame); gray=preview(rgb); metrics=measure(anchor,gray,af,features(gray))
            path=output/f'frame_{i:08d}.png'; Image.fromarray(rgb).save(path)
            candidates.append(dict(image=str(path),frame_index=i,time_seconds=float(frame.time) if frame.time is not None else None,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),width=rgb.shape[1],height=rgb.shape[0],pose_verified=False,**metrics))
    result=dict(anchor=str(anchor_path),video=str(video_path),stride=stride,truncated=truncated,candidates=candidates,geometry_verified=False)
    with (output/'candidates.json').open('x',encoding='utf-8') as f: json.dump(result,f,indent=2,allow_nan=False)
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('anchor'); p.add_argument('video'); p.add_argument('output'); p.add_argument('--stride',type=int,default=6); p.add_argument('--max-frames',type=int,default=300); a=p.parse_args(); analyze(a.anchor,a.video,a.output,a.stride,a.max_frames)
