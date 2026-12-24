"""Photo agrandie hors de l'atelier (ComfyUI avec un LoRA de restauration, par exemple) à la place du modèle x4.

Actif seulement si <tete>/agrandissement/ existe. L'atelier y dépose entrees/<vue>.png ; l'image agrandie se
range dans sorties/<vue>.png. Le détail d'une telle image est inventé par le modèle : il ne sert qu'à la texture,
jamais à la forme, et la photo d'origine n'est pas modifiée.
"""
from pathlib import Path

import numpy as np
from PIL import Image

ECART_MAX = 20.0     # écart moyen (0..255) toléré entre la sortie réduite et la photo
FORMAT_MAX = 0.02    # écart de proportions toléré (les modèles arrondissent les côtés à un multiple)


def dossier(tete):
    d = Path(tete) / 'agrandissement'
    return d if d.is_dir() else None


def preparer(d, vue, rgb, sortie):
    """écrit entrees/<vue>.png ; si sorties/<vue>.png existe, la contrôle, l'écrit en `sortie` et rend son écart."""
    (d / 'entrees').mkdir(exist_ok=True)
    (d / 'sorties').mkdir(exist_ok=True)
    photo = Image.fromarray(rgb)
    photo.save(d / 'entrees' / f'{vue}.png')
    donnee = d / 'sorties' / f'{vue}.png'
    if not donnee.is_file():
        return None
    grande = Image.open(donnee).convert('RGB')
    w, h = photo.size
    if grande.width <= w or abs(grande.height / grande.width / (h / w) - 1) > FORMAT_MAX:
        raise ValueError(f'{donnee.name} : {grande.width}x{grande.height} attendu plus grand que {w}x{h}, mêmes proportions')
    grande = grande.resize((grande.width, round(h * grande.width / w)), Image.LANCZOS)
    ecart = float(np.abs(np.asarray(grande.resize((w, h), Image.LANCZOS), float) - np.asarray(rgb, float)).mean())
    if ecart > ECART_MAX:
        raise ValueError(f'{donnee.name} : trop différente de la photo (écart moyen {ecart:.0f} sur 255), recadrage ou retouche ?')
    grande.save(sortie)
    return ecart
