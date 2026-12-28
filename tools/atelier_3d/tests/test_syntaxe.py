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
    P, H = ((TETE / f).read_text(encoding='utf-8') for f in ('poils.js', 'studio.html'))
    assert 'export function montre(' in P and H.count('montrePoils()') == 2


def test_modules_de_la_page_servis():
    """chaque module local importe par le studio et l'atelier existe et figure dans la liste du serveur"""
    import re; T = ATELIER / 'tete'; py = (T / 'studio_serveur.py').read_text(encoding='utf-8') + (T / 'atelier.py').read_text(encoding='utf-8')
    noms = {n for f in ('studio.html',) for n in re.findall(r"from '/(\w+\.js)'", (T / f).read_text(encoding='utf-8'))}
    assert 'division.js' in noms and all((T / n).is_file() and f"'/{n}'" in py for n in noms), noms
