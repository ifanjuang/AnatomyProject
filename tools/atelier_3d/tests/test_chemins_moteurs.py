"""aucun script ne vise un moteur a l'ancien emplacement <racine>/<moteur> : il faut passer par chemins.moteur()"""
import re
from pathlib import Path
T = Path(__file__).resolve().parents[1] / 'tete'
MOTEURS = ('DAT-SR', 'FaceAlign', 'Kandinsky', 'SAFE-Hair', 'GNM', 'BioSkin', 'InfiniSplat', 'FaceLift', 'LAM', 'UIKA', 'DenseMarks', 'SAM3D-Body', 'HeadAvatars')


def test_pas_d_ancien_emplacement():
    m = '|'.join(map(re.escape, MOTEURS)); vieux = re.compile(rf"""(?:\{{RAC\}}|RAC\s*\+\s*[rf]*['"])[/\\]+(?:{m})[/\\'"]""")
    assert not [f'{f.name}:{i}' for f in T.glob('*.py') for i, l in enumerate(f.read_text(encoding='utf-8').splitlines(), 1) if vieux.search(l)]
