"""Chaque script de l'atelier compile : la plupart ne tournent que sur le poste GPU et ne sont importes par aucun autre test."""
from pathlib import Path
import pytest

ATELIER = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize('f', sorted(ATELIER.glob('tete/*.py')) + sorted(ATELIER.glob('scripts/*.py')), ids=lambda f: f.name)
def test_compile(f):
    compile(f.read_text(encoding='utf-8-sig'), str(f), 'exec')


def test_modes_sans_conflit():
    """duvet lie a la couche qui le porte, annulation et fenetre Affichage fermees en splats, sortie possible de la superposition"""
    TETE = Path(__file__).resolve().parents[1] / 'tete'
    J, P, H, C = ((TETE / f).read_text(encoding='utf-8') for f in ('atelier.js', 'poils.js', 'studio.html', 'atelier.css'))
    assert 'export function montre(' in P and H.count('montrePoils()') == 2
    assert "aff.aspect === 'avatar'; q('an').disabled" in J and "['a:avatar', 'Splats']" in J and J.count('fermeAff();') == 2
    assert 'ETAPES.length - 1' in J and '#aff{display:none}' not in C
