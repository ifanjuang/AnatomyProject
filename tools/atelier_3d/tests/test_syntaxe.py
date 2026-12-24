"""Chaque script de l'atelier compile : la plupart ne tournent que sur le poste GPU et ne sont importes par aucun autre test."""
from pathlib import Path
import pytest

ATELIER = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize('f', sorted(ATELIER.glob('tete/*.py')) + sorted(ATELIER.glob('scripts/*.py')), ids=lambda f: f.name)
def test_compile(f):
    compile(f.read_text(encoding='utf-8-sig'), str(f), 'exec')
