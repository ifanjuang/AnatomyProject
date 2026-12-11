"""Independent SAPIENS2 body-part labels on an immutable HD context.
No automatic mesh semantics, identity assignment, geometry edits or training.
"""
import argparse
import json
from pathlib import Path
import re
import numpy as np
from PIL import Image
from scipy.ndimage import binary_erosion
from hd_context import load
from metric_integrity import digest
from metric_artifacts import atomic_manifest
from qualify_real_binding import require, read_json

MODELS={f'facebook/sapiens2-seg-{v}' for v in ('0.4b','0.8b','1b','5b')}


def labels_contract(labels, ids, hw):
    require(isinstance(ids,dict) and len(ids)==29, 'expected Sapiens2 29-class taxonomy')
    names={int(k):v for k,v in ids.items()}
    require(set(names)==set(range(29)) and all(isinstance(v,str) and v.strip() for v in names.values()) and len(set(names.values()))==29,'invalid label taxonomy')
    labels=np.asarray(labels)
    require(labels.shape==tuple(hw) and labels.dtype.kind in 'iu' and labels.size and labels.min()>=0 and labels.max()<29,'invalid aligned semantic labels')
    return labels.astype(np.uint8),names


def map_regions(labels,names,mapping,erosion=2):
    """Explicit names -> common template namespace. Omitted labels stay unknown.
    Erode each original class independently, even when two classes share ID.
    No confidence claim is made from the argmax or erosion.
    """
    labels,names=labels_contract(labels,names,labels.shape)
    require(type(erosion)==int and 0<=erosion<=32,'invalid semantic erosion')
    require(isinstance(mapping,dict) and bool(mapping) and set(mapping)<=set(names.values()),'unknown or missing label mapping')
    require(all(type(v)==int and 0<=v<=2147483647 for v in mapping.values()),'invalid mapped region IDs')
    require(all('background' not in k.casefold() for k in mapping),'background cannot be admitted')
    region=np.full(labels.shape,-1,np.int32);allowed=np.zeros(labels.shape,bool)
    for i,name in names.items():
        if name not in mapping:continue
        m=labels==i;region[m]=mapping[name];allowed|=binary_erosion(m,iterations=erosion,border_value=0) if erosion else m
    return region,allowed


def run(context,output,*,model,revision,allow_download=False):
    import torch,transformers,logging
    from sapiens_hf_export import REVIEWED_TRANSFORMERS
    require(transformers.__version__ in REVIEWED_TRANSFORMERS,'unreviewed Transformers version')
    require(model in MODELS and re.fullmatch('[a-f0-9]{40}',revision or '') is not None,'pinned supported segmentation model required')
    ctx=Path(context).resolve(strict=True);r,image,K=load(ctx);out=Path(output).resolve();job=Path(r['job']).resolve()
    require(not out.exists() and not out.is_relative_to(ctx) and not out.is_relative_to(job),'new independent output required')
    sha=digest(image);ch=digest(ctx/'context.json');hw=tuple(r['target_hw'])
    require(torch.cuda.is_available(),'CUDA required')
    from gpu_budget import configure
    configure(torch,logging.getLogger(__name__))
    from transformers import AutoImageProcessor,Sapiens2ForSemanticSegmentation
    opts=dict(revision=revision,local_files_only=not allow_download,trust_remote_code=False)
    processor=AutoImageProcessor.from_pretrained(model,**opts);net=Sapiens2ForSemanticSegmentation.from_pretrained(model,**opts).eval().to('cuda')
    require(net.config.model_type=='sapiens2' and getattr(net.config,'_commit_hash',None) in (None,revision),'segmentation model mismatch')
    require(getattr(processor,'do_pad',None) is False and getattr(processor,'do_center_crop',None) is False and getattr(processor,'do_resize',None) is True,'segmentation requires full-image resize without crop/pad')
    with Image.open(image) as im:inputs=processor(im.convert('RGB'),return_tensors='pt').to('cuda')
    with torch.inference_mode():
        pred=net(**inputs)
        raw=tuple(pred.logits.shape);require(len(raw)==4 and raw[:2]==(1,29) and bool(torch.isfinite(pred.logits).all()),'invalid segmentation logits')
        post=processor.post_process_semantic_segmentation(pred,target_sizes=[hw]);require(len(post)==1,'unexpected segmentation batch')
        labels,names=labels_contract(post[0].detach().cpu().numpy(),net.config.id2label,hw)
    require(digest(image)==sha and digest(ctx/'context.json')==ch,'context changed during segmentation')
    out.mkdir(parents=True,exist_ok=False);f=out/'evidence.npz'
    np.savez_compressed(f,labels=labels,reference_intrinsics=K,image_sha256=sha,context_sha256=ch,id2label_json=json.dumps(names,sort_keys=True))
    # Categorical preview only; exact class IDs in NPZ and report.
    palette=np.array([[(37*i)%256,(97*i)%256,(181*i)%256] for i in range(29)],np.uint8)
    Image.fromarray(palette[labels]).save(out/'labels.png')
    report=dict(schema='sharp2.hd_evidence/1',mode='segmentation',status='diagnostic_only',model=model,revision=revision,processor_version=transformers.__version__,target_hw=list(hw),raw_output_hw=list(raw[-2:]),model_input_hw=list(inputs['pixel_values'].shape[-2:]),rgb_sha256=sha,context_sha256=ch,artifact_sha256=digest(f),id2label=names,label_counts={names[i]:int((labels==i).sum()) for i in names},metric_validated=False,geometry_published=False)
    atomic_manifest(out/'report.json',report);return report


def regions(context,evidence,mapping_path,output):
    from prepare_9e_binding import sealed_npz
    ctx=Path(context).resolve(strict=True);r,image,K=load(ctx);folder=Path(evidence).resolve(strict=True);f,rep=sealed_npz(folder,'sharp2.hd_evidence/1','segmentation');mapping_path=Path(mapping_path).resolve(strict=True)
    sha=digest(image);ch=digest(ctx/'context.json');require(rep['rgb_sha256']==sha and rep['context_sha256']==ch,'semantic context mismatch')
    config=read_json(mapping_path);namespace=config['region_namespace'];require(isinstance(namespace,str) and namespace.strip() and config['model']==rep['model'] and config['revision']==rep['revision'],'explicit taxonomy and namespace required')
    hashes={str(p):digest(p) for p in (f,folder/'report.json',mapping_path,image,ctx/'context.json')}
    with np.load(f,allow_pickle=False) as a:
        require(str(a['image_sha256'].item())==sha and str(a['context_sha256'].item())==ch and np.allclose(a['reference_intrinsics'],K,rtol=0,atol=1e-8),'semantic artifact seal mismatch')
        names=json.loads(str(a['id2label_json'].item()));require(names==rep['id2label'],'taxonomy mismatch');labels,_=labels_contract(a['labels'],names,r['target_hw'])
    region,allowed=map_regions(labels,names,config['mapping'],config.get('erosion_px',2));require(allowed.any(),'no admitted semantic pixels')
    require(all(digest(p)==s for p,s in hashes.items()),'semantic sources changed')
    out=Path(output).resolve();require(not out.exists() and all(not out.is_relative_to(p) for p in (ctx,folder,Path(r['job']).resolve(),mapping_path.parent)),'new independent output required')
    out.mkdir(parents=True,exist_ok=False);dst=out/'regions.npz';np.savez_compressed(dst,image_sha256=sha,K=K,region=region,allowed=allowed,region_namespace=namespace)
    report=dict(schema='sharp2.9e.semantic_regions/1',status='diagnostic_only',sha256=digest(dst),input_sha256=hashes,region_namespace=namespace,allowed_pixels=int(allowed.sum()),mapping=config['mapping'],geometry_published=False)
    atomic_manifest(out/'report.json',report);return report


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('infer');a.add_argument('context');a.add_argument('--output',required=True);a.add_argument('--model',default='facebook/sapiens2-seg-1b');a.add_argument('--revision',required=True);a.add_argument('--allow-download',action='store_true')
    b=sub.add_parser('regions');b.add_argument('context');b.add_argument('evidence');b.add_argument('--mapping',required=True);b.add_argument('--output',required=True)
    x=p.parse_args();r=run(x.context,x.output,model=x.model,revision=x.revision,allow_download=x.allow_download) if x.command=='infer' else regions(x.context,x.evidence,x.mapping,x.output)
    print(json.dumps(r,indent=2,allow_nan=False))

if __name__=='__main__':main()
