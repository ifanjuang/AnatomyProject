"""Agrandissement par ComfyUI, sur ce poste seulement. Un ComfyUI a part est demarre (autre port, ses propres dossiers, seulement les noeuds utiles), puis arrete.
Celui de l'utilisateur n'est ni modifie ni utilise, et ses noeuds personnels ne sont pas charges. Le detail ajoute est devine par le modele.
usage : comfy_local.py <travail.json>      travail.json : {"modele": cle, "images": [{"entree", "sortie"}], "facteur": 2, "cote_max": 4096}
Reglages : TETE_COMFY (dossier de main.py), TETE_COMFY_PYTHON, TETE_COMFY_PAQUETS (site-packages en plus), TETE_COMFY_MODELES (dossier models)."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import CH, RAC; _sys.path.pop()
import http.client, json, os, shutil, socket, subprocess, sys, time, urllib.error, urllib.request, uuid
from pathlib import Path
# cle : (nom, ce que ca fait, dossier des poids, fichier)
MODELES = {'seedvr2': ('SeedVR2 3B', 'Très net, peut ajouter des reflets dans les yeux', 'SEEDVR2', 'seedvr2_ema_3b_fp8_e4m3fn.safetensors'), 'seedvr2_7b': ('SeedVR2 7B net', 'Plus net, plus lent', 'SEEDVR2', 'seedvr2_ema_7b_sharp_fp16.safetensors'),
           'faceup': ('4xFaceUpDAT', 'Fait pour les visages', 'upscale_models', '4xFaceUpDAT.pth'), 'faceupsharp': ('4xFaceUpSharpDAT', 'Fait pour les visages, plus net', 'upscale_models', '4xFaceUpSharpDAT.pth'), 'nomos': ('4xNomos8k HAT-L', 'Photo, prudent', 'upscale_models', '4xNomos8kHAT-L_otf.pth'), 'ultrasharp': ('4x UltraSharp V2', 'Très net', 'upscale_models', '4x-UltraSharpV2.safetensors'),
           'kandinsky': ('Kandinsky ImageSR 2', 'Net, garde le regard et les couleurs', 'diffusion_models', 'kandinsky-sr/kandinsky_image_sr_2.0_bf16.safetensors'), 'dlss5': ('DLSS 5', 'Relief de peau, ternit un peu les couleurs', '', '')}
VAE, NOEUD = 'ema_vae_fp16.safetensors', 'seedvr2_videoupscaler'
NOEUDS = {'seedvr2': NOEUD, 'seedvr2_7b': NOEUD, 'kandinsky': 'ComfyUI-KandinskySR', 'dlss5': 'ComfyUI-DLSS5-Enhancer'}      # noeuds ComfyUI, deja installes par l'utilisateur
_web = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def racines():
    """dossiers de modeles : celui de l'outil, puis celui que ComfyUI declare a Windows"""
    return [Path(x) for x in dict.fromkeys((CH['COMFY_MODELES'], os.environ.get('COMFYUI_DOWNLOAD_MODEL_BASE'))) if x and Path(x).is_dir()]


_TROUVES = {}


def cherche(dossier, fichier):
    """nom d'un modele tel que ComfyUI l'attend, meme range dans un sous-dossier ; None s'il manque"""
    f = _TROUVES.get((dossier, fichier))                                  # la liste des moteurs le demande souvent
    if f and f[0].is_file(): return f[1]
    for r in racines():
        if p := next((r / dossier).rglob(fichier), None): _TROUVES[dossier, fichier] = p, str(p.relative_to(r / dossier)); return str(p.relative_to(r / dossier))
    return None


def absents():
    m = [t for k, f, t in (('COMFY', 'main.py', 'dossier de ComfyUI (TETE_COMFY)'), ('COMFY_PYTHON', '', 'Python de ComfyUI (TETE_COMFY_PYTHON)')) if not CH[k] or not (Path(CH[k]) / f).exists()]
    return m + ([] if racines() else ['dossier des modèles (TETE_COMFY_MODELES)'])


def etat():
    a = absents(); L = []
    for k, (n, t, d, f) in MODELES.items():
        noeud = Path(CH['COMFY'] or '.') / 'custom_nodes' / NOEUDS.get(k, ''); veut = [f'{d}/{f}'] * bool(f) + [f'SEEDVR2/{VAE}'] * (d == 'SEEDVR2') + ['vae/ae.safetensors'] * (k == 'kandinsky')
        m = list(a) or [x for x in veut if not any((r / x).is_file() for r in racines())] + ([] if noeud.is_dir() else [f'nœud ComfyUI {noeud.name}']) + ([] if k != 'dlss5' or (noeud / 'runtime/nvngx_dlssnr.dll').is_file() else ['fichiers NVIDIA de DLSS 5'])
        L.append({'cle': k, 'nom': n, 'texte': t, 'manque': m})
    return L


def taille(l, h, facteur, cote_max):
    """taille voulue : jamais plus petite que l'entree, plus grand cote borne"""
    f = max(1., min(float(facteur), cote_max / max(l, h))); return round(l * f), round(h * f)


DLSS = ((1, '1x (DLAA / native)'), (1.5, '1.5x (Quality)'), (2, '2x (Performance)'), (3, '3x (Ultra Performance)'))


def graphe(modele, entree, l, h, k=2):
    """travail de ComfyUI : image lue, agrandie, ramenee a la taille voulue, ecrite"""
    _, _, d, f = MODELES[modele]; g = {'1': {'class_type': 'LoadImage', 'inputs': {'image': entree}}}
    if d == 'SEEDVR2':
        g |= {'2': {'class_type': 'SeedVR2LoadDiTModel', 'inputs': {'model': f, 'device': 'cuda:0'}}, '3': {'class_type': 'SeedVR2LoadVAEModel', 'inputs': {'model': VAE, 'device': 'cuda:0', 'encode_tiled': True, 'decode_tiled': True}},
              '4': {'class_type': 'SeedVR2VideoUpscaler', 'inputs': {'image': ['1', 0], 'dit': ['2', 0], 'vae': ['3', 0], 'seed': 42, 'resolution': min(l, h), 'max_resolution': max(l, h), 'batch_size': 1, 'color_correction': 'lab'}}}
    elif modele == 'kandinsky':
        g |= {'2': {'class_type': 'KandinskyImageSRLoader', 'inputs': {'model': f.replace('/', os.sep)}}, '3': {'class_type': 'VAELoader', 'inputs': {'vae_name': 'ae.safetensors'}},
              '4': {'class_type': 'KandinskyImageSRUpscale', 'inputs': {'model': ['2', 0], 'vae': ['3', 0], 'image': ['1', 0], 'scale': '2x' if k <= 2.01 else '4x', 'creativity': 0}}}
    elif modele == 'dlss5':
        g |= {'2': {'class_type': 'DLSS5Settings', 'inputs': {'upscaling_mode': next(t for v, t in DLSS if k <= v + .01 or v == 3), 'nr_style': 'Natural', 'runtime_dir': str(Path(CH['COMFY']) / 'custom_nodes' / NOEUDS['dlss5'] / 'runtime')}}, '4': {'class_type': 'DLSS5EnhanceImages', 'inputs': {'images': ['1', 0], 'settings': ['2', 0]}}}
    else: g |= {'2': {'class_type': 'UpscaleModelLoader', 'inputs': {'model_name': f}}, '4': {'class_type': 'ImageUpscaleWithModel', 'inputs': {'upscale_model': ['2', 0], 'image': ['1', 0]}}}
    return g | {'5': {'class_type': 'ImageScale', 'inputs': {'image': ['4', 0], 'upscale_method': 'lanczos', 'width': l, 'height': h, 'crop': 'disabled'}}, '6': {'class_type': 'SaveImage', 'inputs': {'images': ['5', 0], 'filename_prefix': 'sortie'}}}


class Comfy:
    def __init__(self, *modeles, options=()): self.options = options; self.noeuds = list(dict.fromkeys(NOEUDS[m] for m in modeles or MODELES if m in NOEUDS and (Path(CH['COMFY']) / 'custom_nodes' / NOEUDS[m]).is_dir())) or [NOEUD]      # seulement ceux qui servent

    def __enter__(self):
        a = absents()
        if a: raise ValueError('ComfyUI : il manque ' + ', '.join(a))
        self.D = Path(os.environ.get('TEMP') or RAC + '/tmp') / f'comfy-{uuid.uuid4().hex[:8]}'
        for x in ('entree', 'sortie', 'temp', 'user'): (self.D / x).mkdir(parents=True)
        (self.D / 'modeles.yaml').write_text(''.join(f"atelier{i}:\n  base_path: '{m.as_posix()}'\n  upscale_models: 'upscale_models/'\n  diffusion_models: 'diffusion_models/'\n  vae: 'vae/'\n  seedvr2: 'SEEDVR2/'\n  loras: 'loras/'\n  text_encoders: |\n    text_encoders/\n    clip/\n" for i, m in enumerate(racines())), encoding='utf-8')
        with socket.socket() as s: s.bind(('127.0.0.1', 0)); self.port = s.getsockname()[1]
        env = {k: v for k, v in os.environ.items() if k not in ('SSLKEYLOGFILE', 'PYTHONHOME')}      # SSLKEYLOGFILE fait planter leur Python au demarrage
        env |= {'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8', 'HF_HUB_OFFLINE': '1', 'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONPATH': CH['COMFY_PAQUETS']}
        d = self.D.as_posix(); self.j = (self.D / 'journal.txt').open('w', encoding='utf-8')
        self.p = subprocess.Popen([CH['COMFY_PYTHON'], '-s', f"{CH['COMFY']}/main.py", '--listen', '127.0.0.1', '--port', str(self.port), '--disable-auto-launch', '--offline', '--disable-all-custom-nodes', '--whitelist-custom-nodes', *self.noeuds, '--input-directory', d + '/entree', '--output-directory', d + '/sortie',
                                   '--temp-directory', d + '/temp', '--user-directory', d + '/user', '--database-url', 'sqlite:///:memory:', '--extra-model-paths-config', d + '/modeles.yaml', *self.options], stdout=self.j, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env, cwd=CH['COMFY'], creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        try:
            for _ in range(180):
                if self.p.poll() is not None: raise ValueError('ComfyUI ne démarre pas : ' + self.fin())
                try: self.lit('/system_stats'); return self
                except (OSError, http.client.HTTPException, ValueError): time.sleep(1)      # port libre : Windows peut le relier a lui-meme avant que ComfyUI n'ecoute
            raise ValueError('ComfyUI ne répond pas après 3 min')
        except BaseException: self.__exit__(); raise

    def __exit__(self, *x):
        if self.p.poll() is None:
            if sys.platform == 'win32': subprocess.run(['taskkill', '/PID', str(self.p.pid), '/T', '/F'], capture_output=True)
            else: self.p.terminate()
            self.p.wait(30)
        self.j.close()
        for _ in range(5):                                                # dossier a nous : les photos n'y restent pas
            shutil.rmtree(self.D, ignore_errors=True)
            if not self.D.exists(): break
            time.sleep(1)

    def fin(self): self.j.flush(); return ' | '.join((self.D / 'journal.txt').read_text(encoding='utf-8', errors='replace').strip().splitlines()[-4:])[-500:]
    def lit(self, u, corps=None): return json.loads(_web.open(urllib.request.Request(f'http://127.0.0.1:{self.port}{u}', data=None if corps is None else json.dumps(corps).encode(), headers={'Content-Type': 'application/json'}), timeout=30).read() or b'{}')

    def complete(self, g):
        """reglages demandes par la version installee et absents d'ici : leur valeur de depart"""
        for x in g.values():
            for k, v in self.lit('/object_info/' + x['class_type'])[x['class_type']]['input'].get('required', {}).items():
                if k not in x['inputs'] and len(v) > 1 and 'default' in v[1]: x['inputs'][k] = v[1]['default']
        return g

    def agrandit(self, im, modele, facteur=2, cote_max=4096):
        """image PIL -> image PIL agrandie, memes proportions"""
        from PIL import Image
        l, h = taille(*im.size, facteur, cote_max); n = uuid.uuid4().hex + '.png'; im.convert('RGB').save(self.D / 'entree' / n)
        f = self.execute(self.complete(graphe(modele, n, l, h, l / im.width)), '6')[0]
        with Image.open(f) as o: o = o.convert('RGB')
        f.unlink(); (self.D / 'entree' / n).unlink(); return o

    def execute(self, g, sortie, veille=lambda: None):
        """lance un travail et rend les images du noeud `sortie` ; veille : appelee pendant l'attente, peut lever une erreur"""
        try: i = self.lit('/prompt', {'prompt': g})['prompt_id']
        except urllib.error.HTTPError as e: raise ValueError('ComfyUI refuse le travail : ' + e.read().decode('utf-8', 'replace')[:400])
        while not (r := self.lit(f'/history/{i}')).get(i, {}).get('status', {}).get('completed'):
            if self.p.poll() is not None or r.get(i, {}).get('status', {}).get('status_str') == 'error': raise ValueError('ComfyUI : ' + (next((x[1].get('exception_message', '') for x in r.get(i, {}).get('status', {}).get('messages', []) if x[0] == 'execution_error'), '') or self.fin()))
            veille(); time.sleep(.5)
        return [self.D / 'sortie' / s['subfolder'] / s['filename'] for s in r[i]['outputs'][sortie]['images']]


def principal(j):
    from PIL import Image
    if j['modele'] not in MODELES: raise ValueError('modèle inconnu')
    with Comfy(j['modele']) as c:
        for x in j['images']:
            t = time.time()
            with Image.open(x['entree']) as im: a = im.size; o = c.agrandit(im, j['modele'], j.get('facteur', 2), j.get('cote_max', 4096))
            o.save(x['sortie']); print(f"agrandi {a[0]} x {a[1]} -> {o.width} x {o.height}, {MODELES[j['modele']][0]}, {time.time() - t:.0f} s", flush=True)


if __name__ == '__main__':
    try: principal(json.loads(Path(sys.argv[1]).read_text(encoding='utf-8')))
    except ValueError as e: sys.exit(str(e))
