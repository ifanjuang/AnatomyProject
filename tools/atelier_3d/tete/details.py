"""Details poses sur le maillage : cils, sourcils, filet humide, cornee (chacun en option). worker.
usage : details.py <cam.npz> <albedo.png> <dossier cils de la tete> <json {"cils": true|{reglages}, "sourcils": ..., "larme": ..., "cornee": ...}>"""
import sys, json, subprocess
from pathlib import Path
T = Path(__file__).parent; cam, alb, O, J = sys.argv[1], sys.argv[2], Path(sys.argv[3]), json.loads(sys.argv[4]); O.mkdir(parents=True, exist_ok=True); pr = {}
if len(sys.argv) > 6:                                      # photo + mp.json : longueur, densite et teinte lues sur la photo de la personne
    try:
        sys.path.insert(0, str(T)); from controle_yeux import style
        st = style(sys.argv[5], sys.argv[6]); [J.update({k: {**st[k], **(J[k] if isinstance(J[k], dict) else {})}}) for k in st if J.get(k)]
        if J.get('sourcils'): J['sourcils'].update(reperes=sys.argv[6], photo=sys.argv[5])
        print('style lu sur la photo :', json.dumps(st))
    except Exception as e: print('style de la photo illisible, reglages par defaut :', e)
for n in ('cils', 'sourcils', 'larme', 'cornee'):
    for x in [y for k in ((n, 'paupiere', 'coin') if n == 'larme' else (n,)) for y in (*O.glob(f'{k}.*'), *O.glob(f'{k}_*.png'))]: x.unlink()
    if J.get(n):
        r = [json.dumps(J[n])] if isinstance(J[n], dict) else []; pr[n] = subprocess.Popen([sys.executable, '-I', '-W', 'ignore', '-X', 'utf8', str(T / f'{n}.py'), cam, *([alb] if n != 'cornee' else []), str(O), *(r if n != 'cornee' else [])], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8')
ko = []
for n, p in pr.items():
    s = p.communicate()[0].strip().splitlines(); print(s[-1] if s else n)
    if p.returncode or not (O / f'{n}.glb').exists(): ko.append(n)
print('details : ' + ', '.join(n for n in pr if n not in ko) + (' ; impossible : ' + ', '.join(ko) if ko else ''))
