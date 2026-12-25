"""Traduit les expressions GNM de l'atelier en 68 parametres OpenXR (XR_ANDROID_face_tracking). venv GNM, -I.
usage : openxr.py <dossier tete> <sortie.json> <json des poids d'expression affiches>
Modele google/gnm-expression-mapper-v4 (Apache-2.0), telecharge au premier usage et verifie par son empreinte ; aucun poids dans le depot.
Les valeurs viennent des coefficients GNM de l'atelier (curseurs resolus, ou ajustement GNM de la photo), pas d'une mesure sur le maillage."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, json, hashlib, urllib.request, numpy as np
from pathlib import Path

DOSSIER = Path(RAC) / 'models/gnm/v4_0/openxr'
URL = 'https://huggingface.co/google/gnm-expression-mapper-v4/resolve/main/v4_0/tflite/gnm_head_pca_to_openxr/'
EMPREINTES = {'metadata.json': 'd331bceff88edda9d328d1fc5cb475f98cbacd958048ee989dd0df0cfb95f367',
              'model.tflite': '3ad858ea7c74dc6f01af3a76f442717d99de555d19616254a2271d0b5df97ea1'}
CLES = ('input_expression_names', 'output_blendshape_names', 'output_expression_names', 'output_names')


def telecharge(dossier, url, empreintes, ouvre=urllib.request.urlopen):
    """fichiers verifies ; un fichier absent ou different est retelecharge, et rien n'est ecrit s'il ne correspond pas"""
    L = []
    for nom, attendu in empreintes.items():
        p = Path(dossier) / nom; L.append(p)
        if p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest() == attendu: continue
        with ouvre(url + nom, timeout=600) as r: b = r.read()
        if hashlib.sha256(b).hexdigest() != attendu: raise ValueError(f'{nom} : empreinte differente de celle attendue (telechargement refuse ou limite ; reessayer)')
        p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b)
    return L


def fichiers(dossier=DOSSIER, ouvre=urllib.request.urlopen):
    return telecharge(dossier, URL, EMPREINTES, ouvre)


def noms_de_sortie(meta):
    for k, v in meta.items():
        if k != CLES[0] and isinstance(v, list) and len(v) == meta['output_dimension'] and all(isinstance(x, str) for x in v): return v
    raise ValueError('metadata.json : noms de sortie introuvables')


def vecteurs(e, poids):
    """{libelle: coefficients GNM} : neutre, chaque morph, et l'expression affichee (somme ponderee)"""
    noms = [str(x) for x in e['noms']]; C = e['C'].astype(np.float32); V = {'neutre': np.zeros(C.shape[1], np.float32), **dict(zip(noms, C))}
    V['affichee'] = sum((float(w) * C[noms.index(k)] for k, w in poids.items() if k in noms), np.zeros(C.shape[1], np.float32))
    return V


def reordonne(v, composantes, attendues):
    """coefficients dans l'ordre du modele ; refuse s'il manque une composante (autre version de GNM)"""
    ou = {n: i for i, n in enumerate(composantes)}
    manque = [n for n in attendues if n not in ou]
    if manque: raise ValueError(f'composantes GNM absentes ({len(manque)}, dont {manque[0]}) : ce modele attend GNM v4.0 HEAD')
    return v[[ou[n] for n in attendues]][None].astype(np.float32)


def interprete(chemin):
    try: from ai_edge_litert.interpreter import Interpreter
    except ImportError:
        try: from tflite_runtime.interpreter import Interpreter
        except ImportError:
            try: from tensorflow.lite import Interpreter
            except ImportError: raise SystemExit('moteur TFLite absent du venv GNM : installer ai-edge-litert avec le pip de ce venv')
    i = Interpreter(model_path=str(chemin), num_threads=2); i.allocate_tensors(); ent, sor = i.get_input_details()[0]['index'], i.get_output_details()[0]['index']
    def passe(x): i.set_tensor(ent, x); i.invoke(); return i.get_tensor(sor)[0]
    return passe


def principal(tete, sortie, poids, dossier=DOSSIER, moteur=interprete):
    f = Path(tete) / 'studio/expressions_gnm.npz'
    if not f.is_file(): raise SystemExit('pas de coefficients GNM : la tete doit avoir un ajustement GNM, puis rouvrir ses expressions')
    pm, pt = fichiers(dossier); meta = json.loads(pm.read_text(encoding='utf-8')); e = np.load(f); passe = moteur(pt)
    comp = [str(x) for x in e['composantes']]; sorties = noms_de_sortie(meta)
    R = {k: {n: round(float(x), 4) for n, x in zip(sorties, passe(reordonne(v, comp, meta[CLES[0]])))} for k, v in vecteurs(e, poids).items()}
    Path(sortie).write_text(json.dumps({'schema': 'XR_ANDROID_face_tracking', 'modele': 'google/gnm-expression-mapper-v4',
                                        'note': 'coefficients GNM de l’atelier ; correspondance non validee sur la personne', 'expressions': R}, ensure_ascii=False, indent=1), encoding='utf-8')
    return len(R)


if __name__ == '__main__':
    n = principal(sys.argv[1], sys.argv[2], json.loads(sys.argv[3])); print(f'OK openxr : {n} expressions')
