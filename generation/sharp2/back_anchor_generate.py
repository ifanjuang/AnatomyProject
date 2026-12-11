"""Generate and validate a Sharp2 Back Anchor through a generic ComfyUI API workflow.

The workflow remains external. Sharp2 only supplies named references/control images and a
prompt through bindings. A generated image is *not approved* until an independently selected
subject mask passes back_anchor_validate.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from back_anchor_control import prepare
from back_anchor_validate import validate
from comfy_provider import ComfyProvider, ComfyError, load_json
from generator_bridge import parse_sets
from generator_cache import generate_cached

RASTER={'.png','.jpg','.jpeg','.webp','.bmp','.tif','.tiff'}


def _pick_image(result, output_node=None):
    rows=[a for a in result.artifacts if a.local_path and a.local_path.suffix.lower() in RASTER]
    if output_node is not None: rows=[a for a in rows if str(a.node_id)==str(output_node)]
    if len(rows)!=1:
        raise ValueError(f'Back Anchor generation must resolve exactly one raster output; found {len(rows)}. Use --output-node.')
    return rows[0].local_path.resolve()


def run(args):
    root=Path(args.output).resolve();root.mkdir(parents=True,exist_ok=False)
    report={'schema':'sharp2.back_anchor_run.v1','status':'running','approved':False,'started_unix':time.time()}
    try:
        controls=prepare(args.source_image,args.subject_mask,root/'controls',silhouette_mode=args.silhouette_mode,head_fraction=args.head_fraction,simplify_radius=args.simplify_radius)
        workflow=load_json(args.workflow);bindings=load_json(args.bindings);values=parse_sets(args.set)
        values.setdefault('prompt',controls['prompt'])
        values.setdefault('silhouette_strength',controls['recommended_control_strength']['silhouette'])
        values.setdefault('head_control_strength',controls['recommended_control_strength']['head_hair_structure'])
        provider=ComfyProvider(args.url,timeout=args.timeout);provider.health()
        extra={'silhouette_image':Path(controls['controls']['silhouette_image']), 'head_control_image':Path(controls['controls']['head_control_image'])}
        gen_dir=root/'generation'
        if args.cache:
            if not args.cache_fingerprint:raise ValueError('--cache-fingerprint is required with --cache')
            gen=generate_cached(provider,cache_root=Path(args.cache),fingerprint=args.cache_fingerprint,workflow=workflow,bindings=bindings,values=values,
                                input_image=Path(controls['controls']['input_image']),input_images=extra,output_dir=gen_dir)
        else:
            gen=provider.generate(workflow=workflow,bindings=bindings,values=values,input_image=Path(controls['controls']['input_image']),input_images=extra,output_dir=gen_dir)
        image=_pick_image(gen,args.output_node)
        mask=Path(args.generated_mask).resolve() if args.generated_mask else root/'generated-subject.png'
        if args.generated_mask:
            if not mask.is_file():raise FileNotFoundError(mask)
        else:
            cmd=[args.sam_python or sys.executable,str(Path(__file__).with_name('back_anchor_sam.py')),str(image),str(root/'controls'/'back-anchor-control.json'),str(mask),
                 '--model',args.sam_model,'--resolution',str(args.sam_resolution),'--device',str(args.sam_device)]
            if args.sam_revision:cmd += ['--revision',args.sam_revision]
            proc=subprocess.run(cmd,capture_output=True,text=True)
            (root/'sam-worker.log').write_text((proc.stdout or '')+'\n'+(proc.stderr or ''),encoding='utf-8')
            if proc.returncode:raise RuntimeError(f'Back Anchor SAM worker failed ({proc.returncode}); see sam-worker.log')
        validation=validate(root/'controls'/'back-anchor-control.json',image,mask,strict_lighting=args.strict_lighting)
        (root/'back-anchor-validation.json').write_text(json.dumps(validation,indent=2,ensure_ascii=False,allow_nan=False),encoding='utf-8')
        report.update(status='approved' if validation['accepted'] else 'rejected',approved=bool(validation['accepted']),generated_image=str(image),generated_mask=str(mask),
                      control_manifest=str(root/'controls'/'back-anchor-control.json'),validation=str(root/'back-anchor-validation.json'),generation=gen.metadata,finished_unix=time.time())
        (root/'back-anchor-report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False),encoding='utf-8')
        return report
    except Exception as exc:
        report.update(status='failed',approved=False,error=type(exc).__name__,message=str(exc),finished_unix=time.time())
        (root/'back-anchor-report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False),encoding='utf-8')
        raise


def parser():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source_image');p.add_argument('subject_mask');p.add_argument('output');p.add_argument('--workflow',required=True);p.add_argument('--bindings',required=True);p.add_argument('--url',default='http://127.0.0.1:8188');p.add_argument('--timeout',type=float,default=3600.)
    p.add_argument('--silhouette-mode',choices=['body','strict'],default='body');p.add_argument('--head-fraction',type=float,default=.36);p.add_argument('--simplify-radius',type=int);p.add_argument('--set',action='append',default=[],metavar='NAME=VALUE');p.add_argument('--output-node')
    p.add_argument('--cache');p.add_argument('--cache-fingerprint');p.add_argument('--generated-mask');p.add_argument('--sam-python');p.add_argument('--sam-model',default='facebook/sam-vit-base');p.add_argument('--sam-revision');p.add_argument('--sam-resolution',type=int,default=768);p.add_argument('--sam-device',type=int,default=0);p.add_argument('--strict-lighting',action='store_true',help='promote the coarse lateral-lighting diagnostic to a hard validation gate');return p

def main(argv=None):
    a=parser().parse_args(argv)
    try:r=run(a);print(json.dumps({'status':r['status'],'approved':r['approved'],'report':str(Path(a.output).resolve()/'back-anchor-report.json')},indent=2));return 0 if r['approved'] else 3
    except (OSError,ValueError,RuntimeError,ComfyError,json.JSONDecodeError) as e:print(f'ERROR: {e}');return 2
if __name__=='__main__':raise SystemExit(main())
