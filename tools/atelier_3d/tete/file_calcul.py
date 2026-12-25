"""File de calcul de l'atelier : un travail a la fois, les autres attendent leur tour. Aucune bibliotheque en plus.
La file est gardee sur le disque. Apres un redemarrage elle attend un « reprendre » : rien de long ne part tout seul."""
import json, os, threading, time, uuid
from pathlib import Path
GARDES = 30                                                            # travaux finis encore montres


class File:
    """libre() : la machine est-elle disponible ; lance(t) : demarre ; suit() : None pendant le calcul, sinon (code, texte) ; arrete() ; fini(t) : prevenu a la fin de chaque travail"""
    def __init__(self, fichier, libre, lance, suit, arrete, fini=lambda t: None):
        self.f = Path(fichier); self.libre, self.lance, self.suit, self.stop, self.fini = libre, lance, suit, arrete, fini; self.v = threading.RLock(); self.pause = False
        try: self.T = json.loads(self.f.read_text(encoding='utf-8'))
        except (OSError, ValueError): self.T = []
        for t in self.T:
            if t['etat'] == 'cours': self.clot(t, 'echec', 'interrompu : l’atelier a été fermé')
        self.pause = any(t['etat'] == 'attente' for t in self.T)

    def ecrit(self):
        finis = [t for t in self.T if t['etat'] not in ('attente', 'cours')][-GARDES:]; self.T = finis + [t for t in self.T if t['etat'] in ('attente', 'cours')]
        self.f.parent.mkdir(parents=True, exist_ok=True); p = self.f.with_name(self.f.name + '.tmp'); p.write_text(json.dumps(self.T, indent=1, ensure_ascii=False), encoding='utf-8'); os.replace(p, self.f)

    def clot(self, t, etat, texte=''):
        t.update(etat=etat, texte=str(texte)[-400:], fin=time.time())
        try: self.fini(t)
        except Exception as e: print(f'file de calcul : {type(e).__name__} {e}', flush=True)

    def ajoute(self, nom, L):
        """L : [{id, nom}] deja dans l'ordre ; chacun attend les precedents du meme envoi"""
        with self.v:
            if any(t['personne'] == nom and t['calque'] == c['id'] and t['etat'] in ('attente', 'cours') for t in self.T for c in L): raise ValueError('ce calque est déjà dans la file')
            N = []
            for c in L: N.append({'id': uuid.uuid4().hex[:12], 'personne': nom, 'calque': c['id'], 'titre': c['nom'], 'etat': 'attente', 'attend': [i for i in c.get('attend', [])], 'secondes': c.get('secondes'), 'ajout': time.time(), 'debut': None, 'fin': None, 'texte': ''})
            for t in N: t['attend'] = [x['id'] for x in N if x['calque'] in t['attend']] + [x['id'] for x in self.T if x['personne'] == nom and x['calque'] in t['attend'] and x['etat'] in ('attente', 'cours')]
            self.T += N; self.ecrit(); return [t['id'] for t in N]

    def travail(self, i):
        t = next((t for t in self.T if t['id'] == i), None)
        if not t: raise ValueError('travail inconnu')
        return t

    def retire(self, i):
        with self.v:
            t = self.travail(i)
            if t['etat'] == 'cours': self.stop(); t['voulu'] = True; return
            if t['etat'] == 'attente': self.clot(t, 'arrete', 'retiré de la file')
            self.ecrit()

    def monte(self, i):
        """avance d'une place, jamais devant un travail qu'il attend"""
        with self.v:
            t = self.travail(i); L = [x for x in self.T if x['etat'] == 'attente']
            if t not in L: raise ValueError('ce travail n’attend plus')
            k = L.index(t)
            if not k: return
            if L[k - 1]['id'] in t['attend']: raise ValueError(f'il doit attendre « {L[k - 1]["titre"]} »')
            a, b = self.T.index(L[k - 1]), self.T.index(t); self.T[a], self.T[b] = self.T[b], self.T[a]; self.ecrit()

    def reprend(self, oui=True):
        with self.v: self.pause = not oui

    def tour(self):
        """un pas : cloture ce qui est fini, lance le suivant"""
        with self.v:
            t = next((t for t in self.T if t['etat'] == 'cours'), None)
            if t:
                r = self.suit()
                if r is None: return
                code, texte = r; voulu = t.pop('voulu', None) and code; self.clot(t, 'arrete' if voulu else 'echec' if code else 'fini', 'arrêté' if voulu else texte if code else ''); self.ecrit()
            E = {t['id']: t['etat'] for t in self.T}
            for t in self.T:                                             # une source a echoue : ce qui en depend ne part pas sur un vieux resultat
                if t['etat'] == 'attente' and (P := {E.get(i) for i in t['attend']} & {'echec', 'arrete'}):
                    e = 'echec' if 'echec' in P else 'arrete'; self.clot(t, e, 'un calque qu’il utilise n’a pas pu être calculé' if e == 'echec' else 'un calque qu’il utilise a été arrêté'); E[t['id']] = e; self.ecrit()
            if self.pause or not self.libre(): return
            t = next((t for t in self.T if t['etat'] == 'attente'), None)
            if not t: return
            try: self.lance(t)
            except Exception as e: self.clot(t, 'echec', e)
            else: t.update(etat='cours', debut=time.time())
            self.ecrit()

    def boucle(self, pas=1.):
        while True:
            try: self.tour()
            except Exception as e: print(f'file de calcul : {type(e).__name__} {e}', flush=True)
            time.sleep(pas)

    def etat(self):
        with self.v: return {'pause': self.pause, 'travaux': json.loads(json.dumps(self.T))}
