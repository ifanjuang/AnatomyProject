import json,shutil,subprocess,struct
from pathlib import Path
import numpy as np
import pytest
from PIL import Image
from direct_anatomy import export as export_ply
from test_photo_uv import scene
from metric_integrity import digest
from export_ue_texture import export,HEADER,FILES

@pytest.fixture
def source(tmp_path):
    d,m,rgb,ns,z,core,K=scene();s=tmp_path/'source';s.mkdir()
    export_ply(s/'surface.ply',d);Image.fromarray(rgb).save(s/'photo.png')
    np.savez(s/'photo_uv.npz',**m,source_uv_integer=d['uv'],source_row=np.arange(len(d['means'])),schema='sharp2.photo_uv.rows/1')
    normals=np.zeros((*z.shape,3),np.float32);normals[:,:,2]=1
    np.savez(s/'support.npz',depth=z,core=core,native_core=ns,normals_camera=normals)
    r=dict(schema='sharp2.photo_uv/1',status='diagnostic_complete',background_gaussians_added=0,geometry_grid_hw=list(z.shape),photo_hw=list(rgb.shape[:2]),geometry_K=K.tolist(),photo_K=m['photo_K'].tolist(),stats={'gaussians':len(d['means'])},files={k:digest(s/k) for k in FILES},input_sha256={'native_rgb':digest(s/'photo.png')})
    (s/'report.json').write_text(json.dumps(r));return s

def test_exchange_exact_photo_and_mask(source,tmp_path):
    out=tmp_path/'out';r=export(source,out);b=(out/'texture.sptx').read_bytes();h=HEADER.unpack_from(b);n,ph,pw,gh,gw,flags=h[3:9]
    assert flags==1 and h[9].hex()==digest(source/'surface.ply') and digest(out/'surface.ply')==h[9].hex()
    rgba=np.frombuffer(b,dtype=np.uint8,count=ph*pw*4,offset=HEADER.size+n*64).reshape(ph,pw,4)
    with np.load(source/'support.npz') as s:ns=s['native_core']
    rgb=np.asarray(Image.open(source/'photo.png'))
    assert np.array_equal(rgba[ns,:3],rgb[ns]);assert not rgba[~ns].any();assert (rgba[ns,3]==255).all()
    assert r['bytes']==len(b) and not r['renderer_qualified']
    with pytest.raises(ValueError,match='new directory'):export(source,out)

def test_tamper(source,tmp_path):
    with (source/'photo.png').open('ab') as f:f.write(b'x')
    with pytest.raises(ValueError,match='seal mismatch'):export(source,tmp_path/'out')
    assert not (tmp_path/'out').exists()

def test_resealed_wrong_uv_order(source,tmp_path):
    p=source/'photo_uv.npz'
    with np.load(p) as d:m=dict(d)
    m['uv_center']=m['uv_center'][::-1];np.savez(p,**m)
    r=json.loads((source/'report.json').read_text());r['files'][p.name]=digest(p);(source/'report.json').write_text(json.dumps(r))
    with pytest.raises(ValueError,match='projection binding'):export(source,tmp_path/'out')

def test_cpp_reference(source,tmp_path):
    c=shutil.which('g++') or shutil.which('clang++')
    if not c:pytest.skip('C++ compiler unavailable')
    exe=tmp_path/'inspect';src=Path(__file__).parent/'ue_exchange'/'inspect_sptx.cpp'
    subprocess.run([c,'-std=c++17','-O2',str(src),'-o',str(exe)],check=True)
    out=tmp_path/'out';r=export(source,out);p=out/'texture.sptx';args=[str(exe),str(p),digest(out/'surface.ply'),str(r['rows'])]
    assert subprocess.run(args,capture_output=True,check=True,text=True).stdout.startswith(str(r['rows'])+' ')
    assert subprocess.run([*args[:2],'0'*64,args[3]],capture_output=True).returncode!=0
    assert subprocess.run([*args[:3],str(r['rows']+1)],capture_output=True).returncode!=0
    b=p.read_bytes();p.write_bytes(b[:-1]);assert subprocess.run(args,capture_output=True).returncode!=0
    p.write_bytes(b+b'x');assert subprocess.run(args,capture_output=True).returncode!=0
    # corrupt first primitive Z to NaN, then corrupt an invalid RGB texel.
    a=bytearray(b);struct.pack_into('<f',a,HEADER.size+8,float('nan'));p.write_bytes(a);assert subprocess.run(args,capture_output=True).returncode!=0
    a=bytearray(b);off=HEADER.size+r['rows']*64;a[off]=1;p.write_bytes(a);assert subprocess.run(args,capture_output=True).returncode!=0
