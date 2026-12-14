"""Synthetic sealed report + actual native PLY, no GPU or real assets."""
import importlib.util
import json
from pathlib import Path
import numpy as np
import pytest
from PIL import Image
from camera_contract import intrinsics
from metric_integrity import digest
from qualify_native_surfaces import run as export

spec=importlib.util.spec_from_file_location('analyze_native',Path(__file__).resolve().parents[2]/'tools/9f/analyze_native.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)


def write(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(obj),encoding='utf-8')
    return p


@pytest.fixture
def native(tmp_path):
    h,w=24,32; K=intrinsics(160,(h,w)); yy,xx=np.indices((h,w))
    rgb=np.stack((xx*5,yy*7,((xx+yy)%2)*255),-1).astype(np.uint8)
    z=np.full((h,w),2,np.float32); alpha=np.ones_like(z)
    alpha[:2]=0
    p=(np.stack((xx,yy,np.ones_like(xx)),-1)@np.linalg.inv(K).T*z[...,None]).astype(np.float32)
    p[...,0]+=.01
    ctx=tmp_path/'context';ctx.mkdir(); image=ctx/'rgb.png'
    Image.fromarray(rgb).save(image);ih=digest(image)
    context=write(ctx/'context.json',dict(schema='sharp2.hd_context/1',status='diagnostic_only',
                  rgb_sha256=ih,target_hw=[h,w],native_hw=[h,w],reference_K=K.tolist(),
                  native_K=K.tolist(),job=str(tmp_path/'job')))
    ch=digest(context)
    raw=ctx/'points.npz'
    np.savez(raw,points=p,alpha=alpha,axes=np.eye(3),rgb_to_map=[[1,0,0],[0,1,0]],
             image_sha256=ih,mask_sha256='a'*64,model_id='synthetic',
             model_revision='b'*40,convention='sapiens2_hf_xyz_explicit',
             pointmap_stage='metric_postprocessed')
    Ks=K.copy();Ks[0,2]-=.8
    point=write(tmp_path/'point'/'batch-report.json',
                dict(schema='sharp2.9e.pointmap_batch/1',model='synthetic',revision='b'*40,
                     precision='fp32',axes_hypothesis=np.eye(3).tolist(),cases={'x':dict(
                     context=str(ctx),context_sha256=ch,artifact=str(raw),artifact_sha256=digest(raw),
                     mask_sha256='a'*64,returncode=0,camera_report=dict(reprojection=dict(
                     implicit_camera=dict(intrinsics=Ks.tolist()))))}))
    dep=tmp_path/'dp'/'case'/'evidence.npz';dep.parent.mkdir(parents=True)
    np.savez(dep,depth=z,reference_intrinsics=K,representation='camera_z_m',
             image_sha256=ih,context_sha256=ch)
    evidence=dict(schema='sharp2.hd_evidence/1',mode='dp2',model='synthetic-dp2',
                  artifact_sha256=digest(dep),context_sha256=ch,rgb_sha256=ih,target_hw=[h,w])
    write(dep.parent/'report.json',evidence)
    dp=write(dep.parent.parent/'batch-report.json',dict(schema='sharp2.9e.evidence_batch/1',
             stage='dp2',execute=True,cases={'x':dict(context=str(ctx),artifact=str(dep),
             artifact_sha256=digest(dep),status='evidence_ready',returncode=0,report=evidence)}))
    out=tmp_path/'native';export('x',out,point_report=point,dp2_report=dp,stride=1)
    return out/'report.json',K,Ks


@pytest.mark.parametrize('variant',['sapiens_native','dp2_native'])
def test_cpu_sealed_crop_and_row_mapping(native,tmp_path,variant):
    report,K,Ks=native; out=tmp_path/'diag';root=report.parent
    before=digest(root/variant/'surface.ply')
    r=m.run(report,variant,out,crop=(4,4,16,16))
    assert r['status']=='diagnostic_complete' and r['frequency']=='not_requested'
    assert not r['F_ready'] and not r['geometry_published']
    expected=Ks if variant=='sapiens_native' else K
    np.testing.assert_array_equal(r['native_K'],expected)
    k=expected.copy();k[:2,2]-=4
    np.testing.assert_array_equal(r['evaluation_K'],k)
    with np.load(out/'diagnostics.npz',allow_pickle=False) as a,np.load(root/variant/'samples.npz',allow_pickle=False) as s:
        np.testing.assert_array_equal(s['uv'][a['source_row']],a['source_uv'])
        assert len(a['source_row'])==r['selected_rows']
        assert np.isfinite(a['projected_sigma_px']).all()
    assert digest(root/variant/'surface.ply')==before
    assert digest(out/'diagnostics.npz')==r['diagnostics_sha256']


@pytest.mark.parametrize('which',['ply','samples','photo','report_camera','scene','matched','budget','inside','crop'])
def test_reject_unsafe(native,tmp_path,which):
    report,_,_=native;root=report.parent;out=tmp_path/'bad';v='sapiens_native';kw={}
    if which in ('ply','samples'):
        file=root/v/('surface.ply' if which=='ply' else 'samples.npz')
        with file.open('ab') as f:f.write(b'tamper')
    if which=='photo':
        with (tmp_path/'context'/'rgb.png').open('ab') as f:f.write(b'tamper')
    if which in ('report_camera','scene'):
        r=m.read(report)
        if which=='scene':r['domain']='scene'
        else:r['variants'][v]['footprint_K'][0][0]*=2
        write(report,r)
    if which=='matched':v+=' _matched'
    if which=='budget':kw['max_rows']=1
    if which=='inside':out=root/'new'
    if which=='crop':kw['crop']=(30,0,16,16)
    with pytest.raises(ValueError):m.run(report,v,out,**kw)
    assert not out.exists()


def test_frequency_adapter_preserves_all_render_rows(native,tmp_path,monkeypatch):
    report,_,_=native
    def fake(d,photo,mask,k,mode):
        # Synthetic callback only; verify crop and full source row order.
        n=len(d['uv']); assert n>256 and photo.shape==(16,16,3) and mask.shape==(16,16)
        t=np.tile([1.,0.,0.],(n,1))
        return dict(schema='sharp2.frequency_evidence/1',status='diagnostic_only',rows=n,
                    raster_hw=[16,16],tensor_order=['xx','xy','yy'],bands=[
                    dict(radius_px=1,valid_pixels=100,visible_mass=np.arange(n,dtype=float),
                         supported=np.ones(n,bool),target_tensor=t,render_tensor=t*.5,
                         residual_tensor=t*.25,positive_trace_gap=np.ones(n)*.5)]),dict(synthetic=True)
    monkeypatch.setattr(m,'_cuda_frequency',fake)
    out=tmp_path/'diag'
    r=m.run(report,'sapiens_native',out,crop=(4,4,16,16),render=True)
    assert r['frequency']=='diagnostic_only' and not r['native_per_id_parity_verified']
    with np.load(out/'diagnostics.npz',allow_pickle=False) as a:
        np.testing.assert_array_equal(a['r1_visible_mass'],a['source_row'])
        assert a['r1_coupled_supported'].all()
