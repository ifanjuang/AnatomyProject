"""Face Anything écrit un fichier par photo et par carte : seule la géométrie de la photo principale est montrée."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tete'))


def test_points_de_la_photo_principale(tmp_path):
    from formes_libres import trouve
    S = tmp_path / 'splats/externe/faceanything/sortie/ply'
    for d in ('canonical', 'geometry', 'tracks'):
        (S / d).mkdir(parents=True)
        for i in range(3): (S / d / f'frame_{i:04}.ply').write_bytes(b'x' * (10 + 50 * i))
    assert trouve(tmp_path, 'faceanything') == S / 'geometry/frame_0000.ply'
