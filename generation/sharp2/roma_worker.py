"""Persistent localhost-only RoMa-Omega validation worker.

The worker performs dense pair matching, robust fundamental-matrix validation and exports
a low-resolution reverse warp for conservative subject-mask propagation. It does not
estimate or modify the Sharp2 camera pose and never writes a Gaussian scene.
"""
from __future__ import annotations
import argparse,hashlib,inspect,json,os,threading,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import numpy as np
from PIL import Image
from roma_geometry import validate_matches,sparse_confidence_map


def revision_hash(paths):
    h=hashlib.sha256()
    for path in paths:
        
        if path is None:
            h.update(b'<unknown-source>');continue
        q=Path(path).resolve();h.update(str(q).encode());h.update(sha256_file(q).encode())
    return h.hexdigest()

def sha256_file(p):
    h=hashlib.sha256();
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
    return h.hexdigest()

class Backend:
    def __init__(self,weights=None,device='cuda',setting='fast'):
        os.environ.setdefault('COMPILE','0')
        import torch
        torch.set_float32_matmul_precision('highest')
        from romaomega.vggtroma import VGGTRoMa
        import roma_geometry as _rg
        self.backend_revision=revision_hash([Path(__file__),inspect.getsourcefile(VGGTRoMa),inspect.getsourcefile(_rg)])
        self.torch=torch;self.target_device=device;self.resident_device=device;self.default_setting=setting
        if weights:
            p=Path(weights).resolve();state=torch.load(p,map_location=device)
            if isinstance(state,dict) and any(str(k).startswith('module.') for k in state):state={str(k).removeprefix('module.'):v for k,v in state.items() if str(k).startswith('module.')}
            model=VGGTRoMa(VGGTRoMa.Cfg(stage='inference',compile=False));model.load_state_dict(state,strict=False);self.weights_id=sha256_file(p)
        else:
            model=VGGTRoMa();self.weights_id='official-auto-release'
        self.model=model.eval();self.model.apply_setting(setting)
    def ensure_device(self):
        if self.resident_device!=self.target_device:
            self.model.to(self.target_device);self.resident_device=self.target_device
            if self.torch.cuda.is_available():self.torch.cuda.empty_cache()
    def offload(self):
        if self.resident_device!='cpu':
            self.model.to('cpu');self.resident_device='cpu'
            if self.torch.cuda.is_available():self.torch.cuda.empty_cache()
    def _down(self,x,max_side):
        import torch.nn.functional as F
        t=x.permute(0,3,1,2) if x.ndim==4 else x[None].permute(0,3,1,2)
        h,w=t.shape[-2:];s=min(1.,max_side/max(h,w));nh=max(1,round(h*s));nw=max(1,round(w*s))
        if (nh,nw)!=(h,w):t=F.interpolate(t,size=(nh,nw),mode='bilinear',align_corners=False)
        return t.permute(0,2,3,1)[0].detach().float().cpu().numpy()
    def validate(self,a,b,setting='fast',samples=5000,map_resolution=256):
        torch=self.torch;self.ensure_device();self.model.apply_setting(setting);t0=time.perf_counter()
        with torch.inference_mode():pred=self.model.match(a,b)
        sm=self.model.sample(pred,int(samples));matches,overlap=sm[0],sm[1]
        with Image.open(a) as im:wa,ha=im.size
        with Image.open(b) as im:wb,hb=im.size
        k1,k2=self.model.to_pixel_coordinates(matches,H_A=ha,W_A=wa,H_B=hb,W_B=wb)
        k1=k1.detach().float().cpu().numpy();k2=k2.detach().float().cpu().numpy();weights=overlap.detach().float().cpu().numpy().reshape(-1)
        report,a2,b2,w2,inlier=validate_matches(k1,k2,(wa,ha),(wb,hb),weights)
        report.update(setting=setting,samples_requested=int(samples),weights_id=self.weights_id,wall_seconds=time.perf_counter()-t0)
        # Obtain candidate->anchor normalized warp. Precise mode already has BA; otherwise one reverse pass.
        warp_ba=pred.get('warp_BA');overlap_ba=pred.get('overlap_BA')
        if warp_ba is None or overlap_ba is None:
            with torch.inference_mode():rev=self.model.match(b,a)
            warp_ba=rev['warp_AB'];overlap_ba=rev['overlap_AB']
        warp_ba=self._down(warp_ba,int(map_resolution));overlap_ba=self._down(overlap_ba,int(map_resolution))[...,0]
        candidate_conf=sparse_confidence_map(b2,w2,inlier,(wb,hb),out_max=int(map_resolution),radius=3)
        if self.target_device.startswith('cuda') and torch.cuda.is_available():report.update(cuda_peak_allocated_bytes=int(torch.cuda.max_memory_allocated()),cuda_peak_reserved_bytes=int(torch.cuda.max_memory_reserved()))
        return report,dict(kpts_anchor=a2,kpts_candidate=b2,weights=w2,inlier=inlier.astype(np.uint8),warp_ba=warp_ba,overlap_ba=overlap_ba,candidate_confidence=candidate_conf,anchor_size=np.array([wa,ha]),candidate_size=np.array([wb,hb]))

class State:
    def __init__(self,b):self.backend=b;self.lock=threading.Lock()

def make_handler(state):
    class H(BaseHTTPRequestHandler):
        server_version='Sharp2-RoMaOmega/0.1'
        def log_message(self,*a):pass
        def reply(self,code,p):
            b=json.dumps(p,allow_nan=False).encode();self.send_response(code);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
        def do_GET(self):
            if self.path!='/health':return self.reply(404,{'error':'not_found'})
            b=state.backend;self.reply(200,{'ok':True,'backend':'roma-omega','weights_id':b.weights_id,'target_device':b.target_device,'resident_device':b.resident_device,'default_setting':b.default_setting,'backend_revision':b.backend_revision})
        def do_POST(self):
            if self.path in ('/offload','/load'):
                try:
                    with state.lock: state.backend.offload() if self.path=='/offload' else state.backend.ensure_device()
                    return self.reply(200,{'ok':True,'resident_device':state.backend.resident_device})
                except Exception as e:return self.reply(400,{'ok':False,'error':type(e).__name__,'message':str(e)})
            if self.path!='/validate':return self.reply(404,{'error':'not_found'})
            try:
                n=int(self.headers.get('Content-Length','0'));q=json.loads(self.rfile.read(n).decode());a=Path(q['anchor']).resolve();b=Path(q['candidate']).resolve();out=Path(q['output_dir']).resolve()
                if not a.is_file() or not b.is_file():raise FileNotFoundError('anchor/candidate image missing')
                setting=str(q.get('setting','fast'));samples=int(q.get('samples',5000));mr=int(q.get('map_resolution',256))
                if setting not in ('turbo','fast','base','precise'):raise ValueError('invalid RoMa setting')
                if not 128<=samples<=20000 or not 64<=mr<=512:raise ValueError('invalid RoMa request')
                out.mkdir(parents=True,exist_ok=True)
                if state.backend.target_device.startswith('cuda') and state.backend.torch.cuda.is_available():state.backend.torch.cuda.reset_peak_memory_stats()
                with state.lock:r,data=state.backend.validate(str(a),str(b),setting,samples,mr)
                np.savez_compressed(out/'roma_dense.npz',**data)
                (out/'roma_report.json').write_text(json.dumps(r,indent=2,allow_nan=False),encoding='utf-8')
                self.reply(200,{'ok':True,'accepted':r['accepted'],'report_json':str(out/'roma_report.json'),'dense_npz':str(out/'roma_dense.npz'),'metrics':r,'weights_id':state.backend.weights_id})
            except Exception as e:self.reply(400,{'ok':False,'error':type(e).__name__,'message':str(e)})
    return H

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--weights');p.add_argument('--host',default='127.0.0.1');p.add_argument('--port',type=int,default=8791);p.add_argument('--device',default='cuda');p.add_argument('--setting',default='fast',choices=['turbo','fast','base','precise']);p.add_argument('--start-offloaded',action='store_true');a=p.parse_args(argv)
    if a.host not in ('127.0.0.1','localhost','::1'):raise SystemExit('Refusing non-local bind')
    b=Backend(a.weights,a.device,a.setting);
    if a.start_offloaded:b.offload()
    ThreadingHTTPServer((a.host,a.port),make_handler(State(b))).serve_forever()
if __name__=='__main__':main()
