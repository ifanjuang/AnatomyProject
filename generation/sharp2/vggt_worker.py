"""Persistent local VGGT-Omega HTTP worker.

Uses the official facebookresearch/vggt-omega API. Model weights stay resident between calls.
The worker is intentionally localhost-only by default and processes one inference request at a time.
"""
from __future__ import annotations
import argparse, hashlib, inspect, json, os, threading, time
from contextlib import nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def revision_hash(paths):
    h=hashlib.sha256()
    for path in paths:
        
        if path is None:
            h.update(b'<unknown-source>');continue
        p=Path(path).resolve();h.update(str(p).encode());h.update(sha256_file(p).encode())
    return h.hexdigest()

def sha256_file(path: Path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(8*1024*1024), b""): h.update(b)
    return h.hexdigest()


class Backend:
    def __init__(self, checkpoint: Path, *, device="cuda", precision="fp32"):
        import torch
        from vggt_omega.models import VGGTOmega
        from vggt_omega.utils.load_fn import load_and_preprocess_images as _lf
        from vggt_omega.utils.pose_enc import encoding_to_camera as _pc
        self.backend_revision=revision_hash([Path(__file__),inspect.getsourcefile(VGGTOmega),inspect.getsourcefile(_lf),inspect.getsourcefile(_pc)])
        self.torch=torch; self.target_device=device; self.resident_device=device; self.precision=precision; self.checkpoint=Path(checkpoint).resolve()
        if not self.checkpoint.is_file(): raise FileNotFoundError(self.checkpoint)
        self.checkpoint_sha256=sha256_file(self.checkpoint)
        self.model=VGGTOmega().to(device).eval()
        state=torch.load(self.checkpoint, map_location="cpu")
        self.model.load_state_dict(state)
        del state
        if device.startswith("cuda") and torch.cuda.is_available(): torch.cuda.empty_cache()

    def ensure_device(self):
        if self.resident_device != self.target_device:
            self.model.to(self.target_device); self.resident_device=self.target_device
            if self.target_device.startswith('cuda') and self.torch.cuda.is_available(): self.torch.cuda.empty_cache()

    def offload(self):
        if self.resident_device != 'cpu':
            self.model.to('cpu'); self.resident_device='cpu'
            if self.torch.cuda.is_available(): self.torch.cuda.empty_cache()

    def infer(self, image_names, *, image_resolution=512, mode="balanced"):
        torch=self.torch; self.ensure_device(); device=self.target_device
        from vggt_omega.utils.load_fn import load_and_preprocess_images
        from vggt_omega.utils.pose_enc import encoding_to_camera
        images=load_and_preprocess_images(image_names, image_resolution=image_resolution, mode=mode).to(device)
        preprocessed_hw=[int(images.shape[-2]),int(images.shape[-1])]
        if device.startswith("cuda") and torch.cuda.is_available(): torch.cuda.reset_peak_memory_stats()
        t0=time.perf_counter(); ctx=nullcontext()
        if device.startswith('cuda') and self.precision in ('bf16','fp16'):
            ctx=torch.autocast(device_type='cuda',dtype=torch.bfloat16 if self.precision=='bf16' else torch.float16)
        with torch.inference_mode(), ctx: predictions=self.model(images)
        extrinsics,intrinsics=encoding_to_camera(predictions["pose_enc"], predictions["images"].shape[-2:])
        depth=predictions["depth"]
        conf=predictions["depth_conf"]
        def cpu_np(x): return x.detach().float().cpu().numpy()
        metrics={"wall_seconds":time.perf_counter()-t0}
        if device.startswith("cuda") and torch.cuda.is_available():
            metrics.update(cuda_peak_allocated_bytes=int(torch.cuda.max_memory_allocated()), cuda_peak_reserved_bytes=int(torch.cuda.max_memory_reserved()))
        return cpu_np(extrinsics),cpu_np(intrinsics),cpu_np(depth),cpu_np(conf),metrics,preprocessed_hw


class State:
    def __init__(self, backend): self.backend=backend; self.lock=threading.Lock()


def make_handler(state):
    class Handler(BaseHTTPRequestHandler):
        server_version="Sharp2-VGGT/0.1"
        def log_message(self, fmt, *args): pass
        def reply(self, code, payload):
            data=json.dumps(payload, allow_nan=False).encode("utf-8")
            self.send_response(code); self.send_header("Content-Type","application/json"); self.send_header("Content-Length",str(len(data))); self.end_headers(); self.wfile.write(data)
        def do_GET(self):
            if self.path!="/health": return self.reply(404,{"error":"not_found"})
            b=state.backend
            self.reply(200,{"ok":True,"backend":"vggt-omega","checkpoint":str(b.checkpoint),"checkpoint_sha256":b.checkpoint_sha256,"target_device":b.target_device,"resident_device":b.resident_device,"precision":b.precision,"backend_revision":b.backend_revision})
        def do_POST(self):
            if self.path in ('/offload','/load'):
                try:
                    with state.lock:
                        state.backend.offload() if self.path=='/offload' else state.backend.ensure_device()
                    return self.reply(200,{'ok':True,'resident_device':state.backend.resident_device})
                except Exception as e:return self.reply(400,{'ok':False,'error':type(e).__name__,'message':str(e)})
            if self.path!="/infer": return self.reply(404,{"error":"not_found"})
            try:
                n=int(self.headers.get("Content-Length","0")); req=json.loads(self.rfile.read(n).decode("utf-8"))
                images=[str(Path(x).resolve()) for x in req["images"]]
                if not images or any(not Path(x).is_file() for x in images): raise ValueError("all image paths must exist")
                out=Path(req["output_dir"]).resolve(); out.mkdir(parents=True,exist_ok=True)
                resolution=int(req.get("image_resolution",512)); mode=str(req.get("mode","balanced"))
                if resolution not in (256,416,512): raise ValueError("unsupported image_resolution")
                if mode not in ("balanced","max_size"): raise ValueError("unsupported preprocessing mode")
                with state.lock:
                    ext,intr,depth,conf,metrics,preprocessed_hw=state.backend.infer(images,image_resolution=resolution,mode=mode)
                import numpy as np
                np.savez_compressed(out/"vggt_geometry.npz",extrinsics=ext,intrinsics=intr,depth=depth,depth_conf=conf)
                cams={"backend":"vggt-omega","checkpoint_sha256":state.backend.checkpoint_sha256,"images":images,"extrinsics":ext.tolist(),"intrinsics":intr.tolist(),"metrics":metrics,"precision":state.backend.precision,"backend_revision":state.backend.backend_revision,"image_resolution":resolution,"mode":mode,"preprocessed_hw":preprocessed_hw}
                (out/"vggt_cameras.json").write_text(json.dumps(cams,indent=2,allow_nan=False),encoding="utf-8")
                self.reply(200,{"ok":True,"geometry_npz":str(out/"vggt_geometry.npz"),"cameras_json":str(out/"vggt_cameras.json"),"metrics":metrics,"checkpoint_sha256":state.backend.checkpoint_sha256})
            except Exception as e:
                self.reply(400,{"ok":False,"error":type(e).__name__,"message":str(e)})
    return Handler


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--checkpoint",required=True); p.add_argument("--host",default="127.0.0.1"); p.add_argument("--port",type=int,default=8790); p.add_argument("--device",default="cuda"); p.add_argument('--precision',choices=['fp32','bf16','fp16'],default='fp32'); p.add_argument('--start-offloaded',action='store_true')
    a=p.parse_args(argv)
    if a.host not in ("127.0.0.1","localhost","::1"): raise SystemExit("Refusing non-local bind; use a reverse proxy explicitly if remote access is intended")
    backend=Backend(Path(a.checkpoint),device=a.device,precision=a.precision);
    if a.start_offloaded: backend.offload()
    server=ThreadingHTTPServer((a.host,a.port),make_handler(State(backend))); server.serve_forever()

if __name__=="__main__": main()
