"""Chaque fix proposé par l'interface existe dans le serveur de calcul et peut être coupé dans tete.py."""
import ast
import re
from pathlib import Path

R = Path(__file__).resolve().parents[3]


def fixes():
    arbre = ast.parse((R / 'atelier/native.py').read_text(encoding='utf-8'))
    return next(ast.literal_eval(n.value) for n in arbre.body if isinstance(n, ast.Assign) and n.targets[0].id == 'FIXES')


def test_fix_acceptes_et_coupables():
    T = R / 'tools/atelier_3d/tete'; serveur = next(l for l in (T / 'atelier.py').read_text(encoding='utf-8').split('\nCLES = ')[1].split('\nCOUL')[:1])
    tete = (T / 'tete.py').read_text(encoding='utf-8')
    for k in fixes():
        assert f"'{k}'" in serveur, k
        assert re.search(rf"C(\.get\('{k}'|\['{k}'\])", tete), k


def test_aucun_fix_du_calcul_oublie():
    """une étape active par défaut et propre au maillage de tête doit pouvoir être coupée depuis l'interface"""
    tete = (R / 'tools/atelier_3d/tete/tete.py').read_text(encoding='utf-8')
    actives = set(re.findall(r"if (?:P3D and )?C\.get\('(\w+)', True\)", tete))
    assert actives - set(fixes()) <= {'visionneuse', 'hybride', 'groom', 'controle_yeux', 'corps_echelle', 'optim_couleur'}, actives - set(fixes())


def test_traitements_a_force_coupes():
    """mèches, pores et grain : coupés à la génération, remis à leur force normale depuis l'onglet"""
    arbre = ast.parse((R / 'tools/atelier_3d/tete/atelier.py').read_text(encoding='utf-8'))
    # la seule fonction valide() : importer le serveur demanderait les modèles
    morceaux = [n for n in arbre.body if getattr(n, 'name', '') == 'valide' or isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', '') == 'FORCES']
    M = {'CLES': dict.fromkeys(('meches', 'pores', 'grain'), bool)}; exec(compile(ast.Module(morceaux, []), 'atelier.py', 'exec'), M)
    assert M['valide']({'meches': False, 'pores': False, 'grain': False}) == {'meches': 0, 'pores': 0, 'grain': False}
    assert M['valide']({'meches': True, 'pores': True, 'grain': True}) == {'meches': .05, 'pores': .7, 'grain': True}
