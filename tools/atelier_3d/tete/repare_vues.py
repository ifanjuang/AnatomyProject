"""Splats d'une sortie d'Orbite 360 reentraines sur des vues d'eux-memes reparees par Difix. worker, -I.
usage : repare_vues.py rendre <sortie>              -> <sortie>/difix/rendu_*.png et ref.png (la photo, calee sur la vue de face)
        repare_vues.py entraine <sortie> [pas]      apres difix_vues.py ; reecrit gaussians.ply, garde l'ancien dans gaussians_sans_difix.ply
Les vues reparees comptent autant que le tour : 2 fois avec le tour seul, 4 fois avec les hauteurs. Toujours garde : les images du tour, qui portent les
memes defauts, ne peuvent pas juger la reparation."""
import json, shutil, sys
from pathlib import Path
import numpy as np
T = Path(__file__).parent; sys.path.insert(0, str(T))
import entraine_tour as E, orbite360 as O
N = 800
VUES = [(h, a) for h in (0, 30, -30, 15, -15) for a in (-60, -45, -30, -15, 0, 15, 30, 45, 60)]      # (hauteur, cote) en degres


def cameras(S):
    """les 45 cameras des vues reparees, autour de la tete, et la focale commune"""
    C = O.cameras(json.loads((S / 'cameras.json').read_text(encoding='utf-8'))); n = O.IMAGES - 1; V = E.chemin(C, n); H = {h: E.leve(V, h) if h else V for h, _ in VUES}
    return np.stack([H[h][int(round(a * n / 360)) % n] for h, a in VUES]), np.median([k for _, k in C.values()], 0)


def rendre(S):
    import cv2; from PIL import Image
    from banc import temoin_reperes; from tours_hauteur import rendu
    D = S / 'difix'; shutil.rmtree(D, ignore_errors=True); D.mkdir()
    V, K = cameras(S); R, _ = rendu(S / 'gaussians.ply', V, K, N)
    for i, (im, _, _) in enumerate(R): Image.fromarray(im).save(D / f'rendu_{i:03d}.png')
    face = D / f'rendu_{VUES.index((0, 0)):03d}.png'; photo = np.asarray(Image.open(S / 'recadre.png').convert('RGB'))
    pts = lambda p, n: np.float32(temoin_reperes(p, D / 'reperes' / n)[0])[:, :2]
    A, _ = cv2.estimateAffinePartial2D(pts(S / 'recadre.png', 'photo'), pts(face, 'rendu'), method=cv2.LMEDS)
    Image.fromarray(cv2.warpAffine(photo, A, (N, N), flags=cv2.INTER_AREA, borderValue=(128, 128, 128))).save(D / 'ref.png')
    print(f'OK {len(R)} vues rendues', flush=True)


def entraine(S, pas=3000):
    F = sorted((S / 'difix').glob('repare_*.png'))
    if len(F) != len(VUES): raise ValueError('vues réparées incomplètes')
    hauteurs = tuple(d for d in (30, -30) if (S / f'cv_{d}').is_dir() and (S / 'entrainement_hauteurs.json').is_file())
    k = 4 if hauteurs else 2
    E.principal(S, pas, nom='difix', degres=hauteurs, ajout=(F * k, np.concatenate([cameras(S)[0]] * k)), toujours=True)
    shutil.copy2(S / 'gaussians.ply', S / 'gaussians_sans_difix.ply'); shutil.copy2(S / 'gaussians_difix.ply', S / 'gaussians.ply')


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ('rendre', 'entraine'): sys.exit(__doc__)
    S = Path(sys.argv[2])
    if sys.argv[1] == 'rendre': rendre(S)
    else: entraine(S, *map(int, sys.argv[3:4]))


if __name__ == '__main__':
    try: main()
    except ValueError as e: sys.exit(f'Vues réparées : {e}')
