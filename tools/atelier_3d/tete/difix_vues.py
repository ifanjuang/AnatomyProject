"""Repare des rendus de splats avec Difix3D, une photo en reference. venv de Difix, -I.
usage : difix_vues.py <dossier de Difix> <rendu_*.png et ref.png> ; ecrit repare_*.png a cote"""
import sys
from pathlib import Path


def main():
    moteur, d = Path(sys.argv[1]), Path(sys.argv[2])
    sys.path.insert(0, str(moteur / 'code' / 'src'))
    import torch; from PIL import Image; from pipeline_difix import DifixPipeline
    p = DifixPipeline.from_pretrained(str(moteur / 'weights'), local_files_only=True); p.to('cuda'); p.set_progress_bar_config(disable=True)
    ref = Image.open(d / 'ref.png').convert('RGB'); F = sorted(d.glob('rendu_*.png'))
    for f in F:
        im = Image.open(f).convert('RGB')                 # t = 199 : la valeur du depot, la meilleure de 99, 199 et 399 sur nos essais
        p('remove degradation', image=im, ref_image=ref, height=im.height, width=im.width, num_inference_steps=1, timesteps=[199], guidance_scale=0.0,
          generator=torch.Generator('cuda').manual_seed(42)).images[0].save(d / f.name.replace('rendu_', 'repare_'))
    print(f'OK {len(F)} vues reparees', flush=True)


if __name__ == '__main__':
    main()
