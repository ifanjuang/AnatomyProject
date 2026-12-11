"""Synthetic CPU ablation with real render output, no learned inference."""
from pathlib import Path
import argparse
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from camera_contract import intrinsics
from direct_anatomy import build,export
from direct_anatomy_render import render_views
from adaptive_direct import refine,attenuate_children,opacity_retry_needed
from structure_direct import refine_structure,regional_gate
from reference_raster import ReferenceRaster
from metric_artifacts import atomic_manifest


def demo(out):
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    results={};images=[]
    for name in ('texture_plane','curved_surface'):
        h,w=32,48;y,x=np.indices((h,w));K=intrinsics(70,(h,w));a=np.ones((h,w),np.float32)
        z=np.full((h,w),2,np.float32);rgb=np.full((h,w,3),145,np.uint8)
        rgb[:,16:32,0]=np.where(x[:,16:32]%4<2,40,220)
        rgb[:,32:,0]=np.where(x[:,32:]%4<2,50,210);rgb[:,32:,1]=np.where(y[:,32:]%4<2,75,195)
        if name=='curved_surface':z+= (.10*np.sin((x-24)*np.pi/24)+.022*np.sin(x*np.pi/4)*np.sin(y*np.pi/8)).astype(np.float32)
        folder=out/name;folder.mkdir();Image.fromarray(rgb).save(folder/'source.png')
        base,bs=build(z,a,rgb,K,stride=4);d,p,ds=refine(base,z,a,rgb,K,stride=4);s,sp,ss=refine_structure(base,z,a,rgb,K,stride=4)
        report=dict(baseline=bs,four_split=ds,directional=ss,synthetic=True,geometry_published=False)
        views={};data={'base':base,'four_split':d,'directional':s};lineage={'four_split':p,'directional':sp};gates={}
        def render(k,gs):
            target=folder/k;target.mkdir();export(target/'surface.ply',gs)
            views[k]=render_views(gs,K,z.shape,target,backend=ReferenceRaster(),angles=(0,-30,30,-60,60),pivot_z=2)
        for k,gs in data.items():render(k,gs)
        for k in ('four_split','directional'):
            g=regional_gate(folder/'base',folder/k,views['base'],views[k],rgb,a);gates[k]=g
            if opacity_retry_needed(g):
                trial=k+'_opacity';render(trial,attenuate_children(data[k],lineage[k]));gates[trial]=regional_gate(folder/'base',folder/trial,views['base'],views[trial],rgb,a)
        passing=[(v['source']['mse_after'],k) for k,v in gates.items() if v['status']=='diagnostic_gate_passed']
        report['gates']=gates;report['preferred_diagnostic']=min(passing)[1] if passing else 'base';atomic_manifest(folder/'report.json',report);results[name]=report
        images.append((name,folder,report))
    atomic_manifest(out/'report.json',results)
    try:font=ImageFont.truetype('DejaVuSans.ttf',20);small=ImageFont.truetype('DejaVuSans.ttf',15)
    except OSError:font=small=ImageFont.load_default()
    canvas=Image.new('RGB',(1120,830),'#f4f4f4');draw=ImageDraw.Draw(canvas)
    draw.text((16,12),'Sharp2 7G.1D.4 — échantillonnage directionnel',font=font,fill='black')
    draw.text((16,40),'Rendus CPU synthétiques, même caméra ; chaque candidat reste expérimental.',font=small,fill='black')
    for i,(name,folder,r) in enumerate(images):
        top=78+i*365;draw.text((16,top),('Plan texturé' if i==0 else 'Surface courbe texturée')+' — choix du garde-fou : '+r['preferred_diagnostic'],font=font,fill='black')
        for j,k in enumerate(('source','base','four_split','directional')):
            left=16+j*275; title={'source':'Photo synthétique','base':f"Uniforme : {r['baseline']['gaussians']} GS",'four_split':f"4 enfants : {r['four_split']['final_count']} GS",'directional':f"Directionnel : {r['directional']['final_count']} GS"}[k]
            draw.text((left,top+34),title,font=small,fill='black')
            if k=='source':im=Image.open(folder/'source.png')
            else:im=Image.open(folder/k/'yaw_+00_rgb.png')
            canvas.paste(im.resize((246,164),Image.Resampling.NEAREST),(left,top+57))
            if k!='source':
                im=Image.open(folder/k/'yaw_+60_rgb.png');canvas.paste(im.resize((168,112),Image.Resampling.NEAREST),(left,top+227))
                if k!='base':
                    g=r['gates'][k];draw.text((left+171,top+231),f"MSE\n-{100*g['source']['relative_improvement']:.1f}%\nTuiles +\n{g['regional_source']['regressed_tiles']}",font=small,fill='black')
            else:draw.text((left,top+245),'Bas : vue à 60°',font=small,fill='black')
    canvas.save(out/'comparatif.png');return results

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output');a=p.parse_args();demo(a.output)
