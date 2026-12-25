"""Pile de calques : rien n'est ecrase, l'etat se deduit, la file respecte l'ordre."""
import json, os, sys, time
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).parents[1] / 'tete'))
import file_calcul, moteurs, pile, pile_calcul, splats_choix, topologie

FUS = {'base': 'facelift', 'visage': 'sharp', 'raccord_mm': 12}


@pytest.fixture
def R(tmp_path, monkeypatch):
    monkeypatch.setattr(moteurs, 'manque', lambda m: [])
    R = tmp_path / 'sujet'; (R / 'splats').mkdir(parents=True); (R / 'textures').mkdir(); (R / 'textures/albedo.png').write_bytes(b'peau'); (R / 'reglages.json').write_text('{"principale": "a", "vues": {}}')
    for i, (n, x) in enumerate((('tete_facelift', b'FL'), ('tete_sharp', b'SH'), ('tete_fusion', b'FU'))): p = R / f'splats/{n}.ply'; p.write_bytes(x); os.utime(p, (1000 + i, 1000 + i))
    (R / 'splats/choix.json').write_text(json.dumps({'sharp': {'marge': .3}, 'fusion': FUS})); pile.synchronise(R); return R


def C(R, m): return next(c for c in pile.lit(R)['calques'] if c['moteur'] == m and not c['corbeille'])
def E(R, i): return next(c['etat'] for c in pile.decrit(R)['calques'] if c['id'] == i)


def faux(texte):
    def lance(script, *a):
        if script.name == 'splats_choix.py': p = Path(a[0]) / 'splats' / f'{splats_choix.METHODES[a[1]][1][0]}.ply'
        elif script.name == 'moteurs.py': p = Path(a[0]) / 'splats' / f'{moteurs.POSES[a[1]][0]}.ply'
        else: p = Path(a[-2])
        p.write_bytes(texte)
    return lance


def test_reprise_sans_copie_ni_doublon(R):
    P = pile.lit(R); assert {c['moteur'] for c in P['calques']} == {'facelift', 'sharp', 'fusion', 'mesh'} and not (R / 'pile/objets').exists()
    assert C(R, 'sharp')['reglages']['marge'] == .3 and {u['role'] for u in C(R, 'fusion')['utilise']} == {'base', 'visage'}
    assert {E(R, c['id']) for c in P['calques']} == {'ready'}, pile.decrit(R)
    pile.synchronise(R); assert pile.lit(R) == P
    os.utime(R / 'splats/tete_sharp.ply', (3000, 3000)); pile.synchronise(R)      # l'ancien ecran redate un resultat remis : pas un nouveau
    assert len(C(R, 'sharp')['resultats']) == 1 and E(R, C(R, 'sharp')['id']) == 'ready'


def test_source_refaite_apres_la_fusion_met_en_retard(tmp_path, monkeypatch):
    monkeypatch.setattr(moteurs, 'manque', lambda m: [])
    R = tmp_path / 's'; (R / 'splats').mkdir(parents=True); (R / 'reglages.json').write_text('{}')
    for n, t in (('tete_facelift', 5000), ('tete_sharp', 1000), ('tete_fusion', 2000)): (R / f'splats/{n}.ply').write_bytes(n.encode()); os.utime(R / f'splats/{n}.ply', (t, t))
    (R / 'splats/choix.json').write_text(json.dumps({'fusion': FUS})); pile.synchronise(R); assert E(R, C(R, 'fusion')['id']) == 'outdated'


def test_un_calcul_n_ecrase_rien(R):
    i = C(R, 'sharp')['id']; f = C(R, 'fusion')['id']; pile.agir(R, {'action': 'regler', 'id': i, 'reglages': {'marge': .4}}); assert E(R, i) == 'changed' and E(R, f) == 'ready'
    pile_calcul.calcule(R, i, faux(b'SH2')); c = C(R, 'sharp'); assert len(c['resultats']) == 2 and E(R, i) == 'ready' and E(R, f) == 'outdated'
    a, b = c['resultats']; assert pile.chemin(R, a['fichiers']['nuage']).read_bytes() == b'SH' and pile.chemin(R, b['fichiers']['nuage']).read_bytes() == b'SH2'
    pile.synchronise(R); assert len(C(R, 'sharp')['resultats']) == 2
    pile.agir(R, {'action': 'choisir', 'id': i, 'resultat': a['id']}); assert C(R, 'sharp')['reglages']['marge'] == .3 and E(R, i) == 'ready' and E(R, f) == 'ready'


def test_dupliquer_ne_copie_rien_et_reste_independant(R):
    pile.abrite(R); n = len(list((R / 'pile/objets').iterdir())); i = C(R, 'sharp')['id']; d = pile.agir(R, {'action': 'dupliquer', 'id': i})['id']
    assert len(list((R / 'pile/objets').iterdir())) == n == 3 and E(R, d) == 'ready'
    pile_calcul.calcule(R, d, faux(b'SH3')); P = {c['id']: c for c in pile.lit(R)['calques']}; assert len(P[i]['resultats']) == 1 and len(P[d]['resultats']) == 2 and E(R, i) == 'ready'
    pile.synchronise(R); assert len(pile.lit(R)['calques']) == 5


def test_garder_tel_quel_puis_suivre(R):
    f = C(R, 'fusion')['id']; pile_calcul.calcule(R, C(R, 'sharp')['id'], faux(b'X')); assert E(R, f) == 'outdated'
    pile.agir(R, {'action': 'garder_tel_quel', 'id': f}); assert E(R, f) == 'ready'
    vu = {}; pile_calcul.calcule(R, f, lambda s, *a: (vu.update(v=Path(a[2]).read_bytes()), Path(a[3]).write_bytes(b'F2'))); assert vu['v'] == b'SH'
    pile.agir(R, {'action': 'suivre', 'id': f}); assert E(R, f) == 'outdated'


def test_supprimer_protege_et_se_recupere(R):
    i = C(R, 'sharp')['id']; assert pile.agir(R, {'action': 'supprimer', 'id': i}) == {'utilise_par': [C(R, 'fusion')['nom']]} and not C(R, 'sharp')['corbeille']
    pile.agir(R, {'action': 'supprimer', 'id': i, 'confirme': True}); D = pile.decrit(R); assert [c['id'] for c in D['corbeille']] == [i] and E(R, C(R, 'fusion')['id']) == 'ready'
    with pytest.raises(ValueError): pile.agir(R, {'action': 'vider'})
    with pytest.raises(ValueError): pile.agir(R, {'action': 'vider', 'confirme': True}, {'x'})
    assert pile.agir(R, {'action': 'vider', 'confirme': True})['calques'] == 0      # la fusion s'en sert encore
    pile.agir(R, {'action': 'restaurer', 'id': i}); assert C(R, 'sharp')['id'] == i


def test_vider_n_efface_que_ce_qui_ne_sert_plus(R):
    pile.abrite(R); d = pile.agir(R, {'action': 'dupliquer', 'id': C(R, 'sharp')['id']})['id']; pile_calcul.calcule(R, d, faux(b'SEUL')); pile.agir(R, {'action': 'supprimer', 'id': d}); r = pile.agir(R, {'action': 'vider', 'confirme': True})
    assert r == {'calques': 1, 'octets': 4} and (R / 'splats/tete_sharp.ply').read_bytes() == b'SEUL' and all(E(R, c['id']) == 'ready' for c in pile.lit(R)['calques'])
    pile.synchronise(R); assert len(C(R, 'sharp')['resultats']) == 1      # efface : ne revient pas


def test_annuler_refaire_et_versions(R):
    i = C(R, 'sharp')['id']; v = pile.agir(R, {'action': 'version_garder', 'nom': 'avant'})['id']; pile.agir(R, {'action': 'regler', 'id': i, 'reglages': {'marge': .5}}); pile_calcul.calcule(R, i, faux(b'N'))
    pile.agir(R, {'action': 'annuler'}); assert C(R, 'sharp')['reglages']['marge'] == .3 and len(C(R, 'sharp')['resultats']) == 2 and E(R, i) == 'ready'
    pile.agir(R, {'action': 'refaire'}); assert C(R, 'sharp')['reglages']['marge'] == .5 and E(R, i) == 'ready'
    n = pile.agir(R, {'action': 'ajouter', 'sorte': 'splats', 'moteur': 'match'})['id']; pile.agir(R, {'action': 'version_remettre', 'id': v})
    assert C(R, 'sharp')['reglages']['marge'] == .3 and [c['id'] for c in pile.decrit(R)['corbeille']] == [n]
    pile.agir(R, {'action': 'annuler'}); assert C(R, 'match')['id'] == n


def test_entrees_verifiees(R):
    f = C(R, 'fusion')['id']; g = pile.agir(R, {'action': 'ajouter', 'sorte': 'fusion', 'utilise': {'base': f}})['id']
    with pytest.raises(ValueError, match='lui-même'): pile.agir(R, {'action': 'entree', 'id': f, 'role': 'base', 'calque': g})
    with pytest.raises(ValueError, match='posés'): pile.agir(R, {'action': 'entree', 'id': g, 'role': 'visage', 'calque': C(R, 'mesh')['id']})
    with pytest.raises(ValueError, match='visage'): pile.plan(R, [g])
    pile.agir(R, {'action': 'verrou', 'id': f, 'verrou': True})
    with pytest.raises(ValueError, match='verrouillé'): pile.agir(R, {'action': 'regler', 'id': f, 'reglages': {'raccord_mm': 5}})


def test_plan_sources_d_abord(R):
    s, f = C(R, 'sharp')['id'], C(R, 'fusion')['id']; assert [x['id'] for x in pile.plan(R, [f])] == [f]
    pile.agir(R, {'action': 'regler', 'id': s, 'reglages': {'marge': .1}}); L = pile.plan(R, [f]); assert [x['id'] for x in L] == [s, f] and s in L[1]['attend']
    with pytest.raises(ValueError, match='ancien écran'): pile.plan(R, [C(R, 'mesh')['id']])


def test_moteur_absent_garde_son_resultat(R, monkeypatch):
    monkeypatch.setattr(moteurs, 'manque', lambda m: ['dépôt']); i = C(R, 'facelift')['id']; assert E(R, i) == 'unavailable' and [x['nom'] for x in pile.plan(R, [C(R, 'fusion')['id']])] == [C(R, 'fusion')['nom']]
    with pytest.raises(ValueError, match='pas installé'): pile.plan(R, [i])


def test_echec_laisse_l_ancien_resultat(R):
    i = C(R, 'sharp')['id']; m = C(R, 'sharp')['montre']
    with pytest.raises(ValueError, match='pas donné'): pile_calcul.calcule(R, i, lambda *a: None)
    pile.note_echec(R, i, 'panne'); assert E(R, i) == 'failed' and C(R, 'sharp')['montre'] == m; pile.note_echec(R, i, None); assert E(R, i) == 'ready'
    pile_calcul.calcule(R, i, faux(b'ok')); assert E(R, i) == 'ready'


def test_ancien_ecran_apres_modification_du_calque(R):
    i = C(R, 'sharp')['id']; pile.agir(R, {'action': 'regler', 'id': i, 'reglages': {'marge': .1}}); (R / 'splats/tete_sharp.ply').write_bytes(b'ANCIEN'); pile.synchronise(R)
    c = C(R, 'sharp'); assert len(c['resultats']) == 2 and c['reglages']['marge'] == .1      # reglages de l'utilisateur gardes


def test_verrou_laisse_par_un_calcul_arrete(R):
    v = R / 'pile/verrou'; v.write_text('0 mort'); pile.deverrouille(R); assert not v.exists()
    with pile.ouverte(R): pile.deverrouille(R); assert v.exists()
    assert not v.exists()


# ---------- file
class Machine:
    def __init__(self, tmp): self.cours, self.code, self.faits, self.libre = None, None, [], True; self.F = self.neuve(tmp)
    def neuve(self, tmp): return file_calcul.File(tmp / 'f.json', lambda: self.libre and not self.cours, self.lance, self.suit, self.arrete, lambda t: self.faits.append((t['titre'], t['etat'])))
    def lance(self, t):
        if t['titre'] == 'refus': raise ValueError('non')
        self.cours, self.code = t['titre'], None
    def suit(self): return None if self.code is None else (self.code, 'panne')
    def finit(self, code=0): self.code = code; self.cours = None; self.F.tour()
    def arrete(self): self.code, self.cours = 1, None


L_ = lambda *n, **k: [{'id': x, 'nom': x, 'attend': k.get(x, [])} for x in n]


def test_file_un_seul_a_la_fois_et_echec_propage(tmp_path):
    M = Machine(tmp_path); F = M.F; F.ajoute('p', L_('a', 'b', 'c', b=['a'])); F.tour(); F.tour(); assert M.cours == 'a'
    with pytest.raises(ValueError): F.ajoute('p', L_('b'))
    M.finit(1); assert M.cours == 'c' and M.faits == [('a', 'echec'), ('b', 'echec')]; M.finit(); assert M.faits[-1] == ('c', 'fini')
    F.ajoute('p', L_('refus', 'd')); F.tour(); F.tour(); assert M.cours == 'd' and M.faits[-1] == ('refus', 'echec')


def test_file_ordre_retrait_et_arret(tmp_path):
    M = Machine(tmp_path); M.libre = False; F = M.F; a, b, c = F.ajoute('p', L_('a', 'b', 'c', b=['a'])); F.tour(); assert M.cours is None
    with pytest.raises(ValueError): F.monte(b)
    F.monte(c); F.monte(c); M.libre = True; F.tour(); assert M.cours == 'c'; F.retire(c); F.tour(); assert ('c', 'arrete') in M.faits and M.cours == 'a'
    F.retire(a); F.tour(); assert M.faits[-2:] == [('a', 'arrete'), ('b', 'arrete')]      # arrete par l'utilisateur : pas un echec


def test_file_apres_redemarrage_attend(tmp_path):
    M = Machine(tmp_path); M.F.ajoute('p', L_('a', 'b')); M.F.tour(); N = Machine(tmp_path); assert N.F.pause and N.faits == [('a', 'echec')]; N.F.tour(); assert N.cours is None; N.F.reprend(); N.F.tour(); assert N.cours == 'b'


def test_topologie_depuis_la_tete_ou_un_nuage(R, monkeypatch):
    monkeypatch.setattr(topologie, 'manque', lambda t='mhr': [])
    with pytest.raises(ValueError, match='topologie inconnue'): pile.agir(R, {'action': 'ajouter', 'sorte': 'topologie', 'moteur': 'autre'})
    recu = []
    def lance(script, *a):
        recu.append(a); D = Path(a[2]); D.mkdir(); (D / f'{a[1]}.glb').write_bytes(b'G'); (D / 'infos.json').write_text('{}')
    for source, n in (('mesh', 4), ('sharp', 5)):                        # la tete en mesh se passe de nuage ; un nuage est donne en plus
        i = pile.agir(R, {'action': 'ajouter', 'sorte': 'topologie', 'moteur': 'metahuman', 'utilise': {'source': C(R, source)['id']}})['id']; assert E(R, i) == 'draft'
        pile_calcul.calcule(R, i, lance); assert E(R, i) == 'ready' and len(recu[-1]) == n and recu[-1][1] == 'metahuman'
    p = R / 'textures/albedo.png'; p.write_bytes(b'refait'); os.utime(p, (9000, 9000)); pile.synchronise(R)
    assert sorted(c['etat'] for c in pile.decrit(R)['calques'] if c['sorte'] == 'topologie') == ['outdated', 'ready']      # tete refaite : seul le calque qui en part est en retard


def test_topologie_reprise_de_l_ecran(R, monkeypatch):
    monkeypatch.setattr(topologie, 'manque', lambda t='mhr': []); D = R / 'topologie/mhr'; D.mkdir(parents=True); (D / 'mhr.glb').write_bytes(b'G'); pile.synchronise(R); assert not [c for c in pile.lit(R)['calques'] if c['sorte'] == 'topologie']      # incomplet
    (D / 'infos.json').write_text(json.dumps({'nuage': None, 'options': {'grain': .2}})); pile.synchronise(R); c = C(R, 'mhr'); assert c['reglages']['grain'] == .2 and c['utilise'][0]['id'] == C(R, 'mesh')['id'] and E(R, c['id']) == 'ready'
