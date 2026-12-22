"""Lumiere de chaque photo, lue sur la peau : 9 harmoniques par couleur (log de l'eclairement selon la normale, repere camera OpenCV), la texture finale de la tete etant gardee telle quelle. venv-p3d.
usage : lumiere_photos.py <dossier tete> [texture.png] [sortie.json]  -> <tete>/studio/lumieres.json {vue: {"sh": 9x3, "ecart": , "ecart_uni": }}   L'affichage l'applique quand une photo est montree ; aucune texture ni export n'est touche."""
import sys, json, numpy as np, cv2, torch
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); import ajuste_commun as ac


def calcule(R, texture=None, sortie=None):
    R = Path(R); nom = R.name; raw = next(R.glob('travail/9F-bake-uv-*')); rg = json.load(open(R / 'reglages.json', encoding='utf-8')); fo = json.load(open(raw / 'forme.json', encoding='utf-8')); f = R / 'studio' / f'{nom}_albedo.png'; f = Path(texture) if texture else f if f.exists() else R / 'textures/albedo.png'
    T = cv2.imdecode(np.fromfile(str(f), np.uint8), 1)[..., ::-1]; al = ac.t32(ac.lin(cv2.resize(T, (1024, 1024), interpolation=cv2.INTER_AREA) / 255.)).permute(2, 0, 1)[None]; vs = [v for v in fo['vues'] if (raw / v / 'classes.png').exists()]; c = ac.Commun(raw, rg, dict(vues=vs, taille=320)); D = torch.zeros(5023, 3, device=ac.dv); rap = {}
    for uni in (True, False):
        with torch.no_grad(): c.lum[:, 1:] = 0
        op = torch.optim.Adam([dict(params=[c.lum], lr=.05), dict(params=[c.po], lr=4e-4)])
        for k in range(130):
            L = 0
            if k == 90: op.param_groups[0]['lr'] = .015
            for i in range(len(vs)): ph, _c, re, r, m = c.pertes(i, D, al, 1, .35); L = L + ph + .05 * re; rap.setdefault(vs[i], {})['ecart_uni' if uni else 'ecart'] = round(float(r) ** .5, 3)
            L = L + .02 * (c.lum[:, 1:] ** 2).mean() * 9 * len(vs); op.zero_grad(); L.backward()
            if uni: c.lum.grad[:, 1:] = 0
            op.step()
    lu = c.lum.detach().cpu().numpy()
    for v, l in zip(vs, lu): rap[v]['sh'] = np.round(l, 4).tolist()
    (R / 'studio').mkdir(exist_ok=True); Path(sortie or R / 'studio/lumieres.json').write_text(json.dumps(dict(vues=rap, principale=fo['principale'])), encoding='utf-8'); print('OK lumiere des photos : ecart avec la photo (log) ' + ', '.join(f"{v[:5]} {a['ecart_uni']} -> {a['ecart']}" for v, a in rap.items()))


if __name__ == '__main__': calcule(*sys.argv[1:4])
