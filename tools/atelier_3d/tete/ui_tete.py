"""Interface locale de l'outil tete 3D (Gradio). usage : ui.bat  (ou venv-ui\\Scripts\\python.exe -I tete\\ui_tete.py [port=7860])
Tout reste local : serveur sur 127.0.0.1, pas de lien de partage, statistiques Gradio coupees. Le moteur est tete.py (meme que tete.bat) ;
l'interface ne fait que lui passer les reglages. Trois ecrans : Photos (deposer, regler, generer), Resultat (studio 3D, expressions, controle), Export.
Les photos deposees sont copiees dans Face3D/ui_photos/<nom>/ (nom garde) pour que les calculs deja faits soient reutilises."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); import chemins as _ch; RAC = _ch.RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import os, sys, json, shutil, subprocess, threading, queue
from pathlib import Path
os.environ.setdefault('GRADIO_ANALYTICS_ENABLED', 'False')
os.environ.setdefault('GRADIO_TEMP_DIR', (RAC + r'\tmp\gradio'))
import gradio as gr

F = Path((RAC + '/Face3D')); T = Path(_ch.CODE) / 'tete'
W = _ch.WORKER
CFG = json.load(open(T / 'config.json', encoding='utf-8')); SORTIE = Path(CFG['sortie'] or _ch.SORTIE)
PHOTOS = F / 'ui_photos'; TMPG = os.environ['GRADIO_TEMP_DIR']
ENV = {**os.environ, 'TEMP': (RAC + r'\tmp'), 'TMP': (RAC + r'\tmp'), 'PYTHONIOENCODING': 'utf-8'}
EN_COURS = {'p': None}
FORMATS = ['obj', 'ply', 'glb', 'usda', 'splats_ply', 'splat']
sys.path.insert(0, str(T))
from focale_exif import focale as f_exif


def nettoie(nom): return ''.join(c for c in (nom or '').strip() if c.isalnum() or c in '-_')


def liste_photos(fichiers, chemins):
    src = [Path(f) for f in (fichiers or [])] + [Path(p.strip().strip('"')) for p in (chemins or '').splitlines() if p.strip()]
    return [p for p in src if p.exists()], [str(p) for p in src if not p.exists()]


def lignes(table):
    if table is None: return []
    return [list(r) for r in (table.values.tolist() if hasattr(table, 'values') else table) if r and r[0]]


def table_photos(fichiers, chemins):
    """une ligne par photo : nom, focale (auto / exif / pixels), ce que dit l'EXIF"""
    ph, manq = liste_photos(fichiers, chemins); rows = []
    for p in ph:
        try: q, msg = f_exif(p)
        except Exception as e: q, msg = None, f'EXIF illisible ({type(e).__name__})'
        rows.append([p.name, 'auto', f"{q['f_px']:.0f} px ({q['f35']:.0f} mm eq., {q['source']})" if q else msg])
    noms = [r[0] for r in rows]
    return gr.update(value=rows or None), gr.update(choices=noms, value=noms[0] if noms else None), ('Introuvables : ' + ', '.join(manq) if manq else '')


def focales_exif(table):
    return [[r[0], 'exif' if ' px (' in str(r[2]) else r[1], r[2]] for r in lignes(table)]


def tetes_existantes():
    return sorted(p.name for p in SORTIE.iterdir() if (p / 'reglages.json').exists()) if SORTIE.exists() else []


def resultat(nom):
    """studio 3D (iframe), fichiers, mesures, rendus fixes, video"""
    R = SORTIE / (nom or '_'); cache = gr.update(visible=False)
    if not nom or not (R / 'reglages.json').exists():
        return VIDE, None, '', gr.update(value=None, visible=False), gr.update(value=None, visible=False)
    studio = cadre(nom, 'resultat')
    fich = sorted(str(x) for d in ('textures', 'export', 'splats', 'cheveux') if (R / d).exists() for x in (R / d).iterdir() if x.is_file() and (d != 'cheveux' or x.suffix in ('.abc', '.glb')) and not x.name.startswith('travail'))
    txt = '<ul>'
    for f_, titre in (('splats/controle_sharp.json', 'SHARP'), ('splats/controle_sapiens.json', 'Sapiens2')):
        if (R / f_).exists():
            c = json.loads((R / f_).read_text(encoding='utf-8'))
            if 'relief_sur_flame' in c: txt += f"<li><b>{titre}</b> : relief x{c['relief_sur_flame']:.2f} par rapport a FLAME, ecart median {c['ecart_mm_avant']['median']:.1f} -> {c['ecart_mm_apres']['median']:.1f} mm</li>"
    if (R / 'splats' / 'controle_splats.json').exists():
        for k, v in json.loads((R / 'splats' / 'controle_splats.json').read_text(encoding='utf-8')).get('resultats', {}).items():
            txt += f"<li><b>{k}</b> : psnr peau {v.get('psnr_peau')}, trous en tournant {v.get('trous_pct', v.get('trous', '?'))} %</li>"
    rg = json.loads((R / 'reglages.json').read_text(encoding='utf-8'))
    if rg.get('focales_px'): txt += '<li><b>Focales</b> : ' + ', '.join(f'{k} {v:.0f} px' for k, v in rg['focales_px'].items()) + '</li>'
    txt += '</ul><p style="opacity:.75">Relief x1 = SHARP ou Sapiens2 et FLAME d accord. Avec la focale de FLAME, ce rapport bouge : un indice de focale (pas une preuve).</p>'
    rendus = [str(R / f) for f in ('face.jpg', 'trois-quarts.jpg', 'corps.jpg') if (R / f).exists()]
    vid = str(R / 'tete.mp4') if (R / 'tete.mp4').exists() else None
    return studio, fich, txt, gr.update(value=rendus or None, visible=bool(rendus)), gr.update(value=vid, visible=bool(vid))


PORT_STUDIO = 8770


def assurer_studio():
    """serveur du studio 3D a jour : celui qui tourne s'il a la bonne version, sinon un nouveau sur le port libre suivant (un ancien n'est pas arrete)"""
    global PORT_STUDIO
    import socket, time, urllib.request
    v = int((T / 'studio_serveur.py').stat().st_mtime)
    def version(p):
        try: return json.loads(urllib.request.urlopen(f'http://127.0.0.1:{p}/api/version', timeout=2).read()).get('version')
        except Exception: return None
    for p in range(8770, 8790):
        with socket.socket() as so: so.settimeout(.3); pris = so.connect_ex(('127.0.0.1', p)) == 0
        if pris:
            if version(p) == v: PORT_STUDIO = p; return
            continue
        subprocess.Popen([W, '-I', '-u', str(T / 'studio_serveur.py'), str(p)], cwd=str(T), env=ENV,
                         stdout=open(Path(ENV['TEMP']) / f'studio_{p}.log', 'a'), stderr=subprocess.STDOUT, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)); PORT_STUDIO = p
        for _ in range(40):
            if version(p) == v: return
            time.sleep(.25)
        return


def cadre(nom, ecran):
    import time
    if not nom or not (SORTIE / nom / 'reglages.json').exists(): return VIDE
    assurer_studio(); u = f'http://127.0.0.1:{PORT_STUDIO}/?tete={nom}'
    return (f'<iframe src="{u}&ecran={ecran}&t={int(time.time())}" style="width:100%;height:max(560px,calc(100vh - 230px));border:0;border-radius:8px;background:#16161a"></iframe>'
            f'<p style="margin:4px 0;opacity:.75"><a href="{u}" target="_blank">Ouvrir le studio complet dans un onglet</a></p>')


VIDE = '<p style="opacity:.7">Génère une tête dans l’écran Photos, ou ouvre une tête déjà faite.</p>'


ETAPES = ['FLAME', 'Face Anything', 'forme du visage', 'couleur des photos', 'projection des photos', 'Intrinsic', 'projection des albedos', 'retrait des meches', 'assemblage',
          'brillance, pores', 'FreeUV', 'peau detaillee', 'super-resolution', 'texture', 'Kandinsky', 'couleur', 'cheveux', 'splats SHARP',
          'splats Sapiens2', 'splats hybrides', 'juge des splats', 'rendu 3D', 'corps :', 'visionneuse', 'export', 'cheveux en meches', 'fini']

COUL_PH = [('aucune', 'non'), ('peau : memes teinte et lumiere sur toutes les photos', 'peau'), ('blanc auto (HVDualformer)', 'hvd'),
           ('blanc auto + peau', 'hvd+peau')]


def avance(l, progress):
    import re
    m = re.match(r'\[\s*(\d+) s\] (\S.*)', l)
    if not m or m.group(2).startswith(' '): return
    t = m.group(2); i = next((k for k, e in enumerate(ETAPES) if t.startswith(e) and (e != 'cheveux' or not t.startswith('cheveux en meches'))), None)
    if i is not None: progress((i + 1) / len(ETAPES), desc=f'{t[:60]}  ({m.group(1)} s)')


def generer(nom, fichiers, chemins, table, principale, relief, mediane, forme_taille, nez, peau, texture, sr, kand, kand_cre, freeuv,
            temp, dominante, saturation, exposition, teinte, gamma_, sharp, sapiens_sp, combler, conformer, formats, ex_, ey_, ez_, rx, ry, rz,
            tx, ty, tz, unite, cheveux, corps, visionneuse, video, refaire, expert_on, expert_json, sharp_multi=False, coul_ph='non', sap_pas=2, optim_c=True, yeux_m=False, coque=8, gnm_on=False, moteur_forme='gnm', details=('paupieres', 'cils', 'sourcils', 'humide', 'cornee', 'levres', 'groom'), corps_fich=None, corps_chemins='', progress=gr.Progress()):
    nom = nettoie(nom); rien = (gr.update(),) * 5
    if not nom: yield ('Donne un nom a la tete.',) + rien; return
    ph, manq = liste_photos(fichiers, chemins)
    if manq: yield ('Photos introuvables :\n' + '\n'.join(manq),) + rien; return
    if not ph: yield ('Ajoute au moins une photo.',) + rien; return
    if mediane and len(ph) < 3: yield ('La mediane demande au moins 3 photos.',) + rien; return
    d = PHOTOS / nom; d.mkdir(parents=True, exist_ok=True); photos = []
    for p in ph:
        if str(p).startswith(TMPG):
            q = d / p.name
            if not q.exists() or q.stat().st_size != p.stat().st_size: shutil.copy2(p, q)
            photos.append(q)
        else: photos.append(p)
    if principale: photos.sort(key=lambda p: p.name != principale)
    ph_corps = []
    if corps:
        pc, mc = liste_photos(corps_fich, corps_chemins)
        if mc: yield ('Photos du corps introuvables :\n' + '\n'.join(mc),) + rien; return
        for p in pc:
            if str(p).startswith(TMPG):
                (d / 'corps').mkdir(exist_ok=True); q = d / 'corps' / p.name
                if not q.exists() or q.stat().st_size != p.stat().st_size: shutil.copy2(p, q)
                p = q
            ph_corps.append(p)
    couleur = {k: float(v) for k, v, n in (('temperature', temp, 6500), ('dominante', dominante, 0), ('saturation', saturation, 1), ('exposition', exposition, 0),
                                            ('teinte', teinte, 0), ('gamma', gamma_, 1)) if float(v) != n}
    cmd = [W, '-I', '-u', str(T / 'tete.py'), nom, *map(str, photos)]
    if expert_on:
        try: ej = json.loads(expert_json or '{}')
        except ValueError as e: yield (f'Mode expert : JSON invalide ({e})',) + rien; return
        ef = d / 'config_expert.json'; ef.write_text(json.dumps(ej, indent=1, ensure_ascii=False), encoding='utf-8'); cmd += ['--config', str(ef)]
    cmd += ['--forme', moteur_forme or 'gnm', '--set', f'relief={relief}', '--set', f'p3d_taille={int(forme_taille)}', '--set', f'kandinsky_creativite={int(kand_cre)}',
            '--set', f'video={"true" if video else "false"}', '--set', f'sharp_conformer={conformer}',
            '--set', f'echelle={json.dumps([ex_, ey_, ez_])}', '--set', f'rotation_deg={json.dumps([rx, ry, rz])}', '--set', f'translation_m={json.dumps([tx, ty, tz])}',
            '--set', f'unite={unite}', '--set', f'couleur={json.dumps(couleur)}', '--set', f'export={json.dumps(list(formats or []))}',
            '--mediane' if mediane else '--sans-mediane', '--nez' if nez else '--sans-nez', '--peau' if peau else '--sans-peau',
            '--freeuv' if freeuv else '--sans-freeuv', '--cheveux' if cheveux else '--sans-cheveux', '--corps' if corps else '--sans-corps',
            '--visionneuse' if visionneuse else '--sans-visionneuse', '--texture', str(texture), '--kandinsky', str(kand)]
    for r in lignes(table):
        if str(r[1]).strip().lower() not in ('', 'auto'): cmd += ['--focale', f'{r[0]}={str(r[1]).strip()}']
    if principale: cmd += ['--principale', principale]
    for p in ph_corps: cmd += ['--photo-corps', str(p)]
    cmd += ['--couleur-photos', dict(COUL_PH).get(coul_ph, 'non'), '--sapiens-pas', str(int(sap_pas or 2)), '--coque-cheveux', str(float(coque or 0))]
    for ok_, fl in ((sr, '--sr-photos'), (sharp, '--sharp'), (sharp_multi, '--sharp-multi'), (sapiens_sp, '--splats-sapiens'), (combler, '--combler'), (not optim_c, '--sans-optim-couleur'), (yeux_m, '--yeux-maillage'), (gnm_on, '--gnm'), (refaire, '--refaire')):
        if ok_: cmd.append(fl)
    for k in ('paupieres', 'cils', 'sourcils', 'humide', 'cornee', 'levres', 'groom'): cmd += ['--set', f'{k}={"true" if k in (details or []) else "false"}']
    log = 'commande : tete.bat ' + ' '.join(cmd[4:]) + '\n\n'
    yield (log,) + rien
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', env=ENV, cwd=str(F))
    EN_COURS['p'] = p; q_ = queue.Queue()
    def lire():
        for l in p.stdout: q_.put(l)
        q_.put(None)
    threading.Thread(target=lire, daemon=True).start()
    while True:
        try: l = q_.get(timeout=1)
        except queue.Empty: yield (log,) + rien; continue
        if l is None: break
        log += l; avance(l, progress); yield (log,) + rien
    p.wait(); EN_COURS['p'] = None
    if p.returncode: yield (log + f'\nechec (code {p.returncode}). details : {SORTIE / nom / "travail" / "journal.txt"}',) + rien; return
    yield (log + '\nfini.',) + rien


def arreter():
    p = EN_COURS['p']
    if p and p.poll() is None: p.terminate(); return 'arret demande.'
    return 'rien en cours.'


def controler(nom, photo, autres):
    nom = nettoie(nom)
    if not nom or not (SORTIE / nom / 'reglages.json').exists(): return None, 'Choisis une tete deja generee.'
    if not photo: return None, "Ajoute une photo de controle (qui n'a pas servi a construire la tete, de profil de preference)."
    cmd = [W, '-I', '-X', 'utf8', str(T / 'controle_photo.py'), str(SORTIE / nom), nom, str(photo)] + [f'{(SORTIE / a).as_posix()}={a}' for a in (autres or []) if a != nom]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', env=ENV)
    if r.returncode: return None, (r.stdout + r.stderr).strip()[-800:]
    st = Path(photo).stem
    return str(SORTIE / nom / 'controle' / f'{st}.jpg'), ('```\n' + r.stdout.strip()[-800:] + '\n```\n'
            'Ecart en mm entre le contour reel du visage et celui de chaque tete (plus petit = mieux). Un controle, pas une mesure. '
            "Sans ancrage UV (visage de profil non detecte), l'ecart est peu fiable.")


AIDE_EXPERT = json.dumps({k: v for k, v in CFG.items() if k != 'sortie'}, indent=1, ensure_ascii=False)

CSS = '.gradio-container{max-width:none!important}#aller button,#aller{min-height:56px;font-size:18px}'
with gr.Blocks(title='Tête 3D') as app:
    courant = gr.State(None)
    with gr.Row(equal_height=True):
        gr.Markdown('## Tête 3D à partir de photos\nTout est calculé sur ce PC.')
        charge = gr.Dropdown(choices=tetes_existantes(), value=None, label='Ouvrir une tête déjà faite', allow_custom_value=True)
    with gr.Tabs() as onglets:
        with gr.Tab('1. Photos', id='photos'):
            with gr.Row():
                with gr.Column():
                    nom = gr.Textbox(label='Nom de la tête', placeholder='ex. essai-1')
                    fichiers = gr.File(label='Photos (une à cinq, visage bien visible)', file_count='multiple', file_types=['image'], type='filepath')
                    manque = gr.Markdown()
                    principale = gr.Dropdown(label='Photo principale (sinon la plus de face, yeux ouverts)', choices=[], allow_custom_value=True)
                with gr.Column():
                    preset = gr.Radio([('Rapide', 'rapide'), ('Qualité', 'qualite'), ('Pour Unreal', 'Unreal'), ('Splats', 'splats')], value=None, label='Préréglage (facultatif, les valeurs par défaut conviennent)')
                    corps = gr.Checkbox(value=bool(CFG.get('corps')), label='Ajouter le corps, raccordé à la tête (environ 2 minutes de plus)')
                    with gr.Row():
                        go = gr.Button('Générer la tête', variant='primary', scale=3, elem_id='aller'); stop = gr.Button('Arrêter', scale=1)
                    etat = gr.Textbox(label='Étape en cours', lines=1, interactive=False)
                    with gr.Accordion('Journal de la génération', open=False):
                        log = gr.Textbox(label='En cours', lines=14, max_lines=40, autoscroll=True, buttons=['copy'])
                        with gr.Row():
                            j_nom = gr.Dropdown(choices=tetes_existantes(), value=None, label="Journal d'une tête déjà faite", allow_custom_value=True)
                            j_maj = gr.Button('Relire')
                        j_txt = gr.Textbox(label='Journal détaillé (travail/journal.txt)', lines=14, max_lines=40, buttons=['copy'])
            with gr.Accordion('Réglages avancés', open=False):
                with gr.Row():
                    with gr.Column():
                        with gr.Accordion('Photos et focales', open=False):
                            chemins = gr.Textbox(label='Chemins de photos sur le disque (un par ligne)', lines=3)
                            lire = gr.Button('Lire les photos')
                            table = gr.Dataframe(headers=['photo', 'focale', 'EXIF'], datatype=['str', 'str', 'str'], interactive=True, label='Focale par photo : auto (estimée), exif, ou un nombre de pixels')
                            tout_exif = gr.Button("Utiliser l'EXIF quand il est sûr")
                            gr.Markdown("L'EXIF ne sert que si l'image est entière (ni recadrée ni redimensionnée).")
                        with gr.Accordion('Forme', open=False):
                            moteur_forme = gr.Radio([('GNM (Google) : conseillé', 'gnm'), ('Pixel3DMM', 'p3d')], value='p3d' if CFG.get('forme') == 'p3d' else 'gnm', label='Moteur de la forme')
                            relief = gr.Slider(0, 2, value=CFG.get('relief', 1.0), step=.1, label='Relief Face Anything (dosage)')
                            mediane = gr.Checkbox(value=bool(CFG.get('mediane')), label='Médiane du relief sur 3 photos (aide certaines personnes seulement)')
                            forme_taille = gr.Radio([256, 512], value=CFG.get('p3d_taille', 256), label='Résolution du suivi (Pixel3DMM seulement)')
                            nez = gr.Checkbox(value=bool(CFG.get('nez')), label='Correction du nez sur les repères')
                        with gr.Accordion('Peau et texture', open=False):
                            peau = gr.Checkbox(value=True, label='Peau détaillée (plis reels, sans éclairage, reflets, SSS)')
                            texture = gr.Dropdown(['1024', '2048', '4096', '8192', '16384', 'auto'], value=str(CFG.get('texture', 1024)), label='Résolution de la texture (auto = ce que les photos justifient)')
                            sr = gr.Checkbox(value=bool(CFG.get('sr_photos')), label='Super-résolution des photos (détail inféré)')
                            kand = gr.Slider(0, 1, value=float(CFG.get('kandinsky', 0)), step=.05, label='Finition Kandinsky (détail généré ; 0.25 reste credible)')
                            kand_cre = gr.Slider(0, 8, value=int(CFG.get('kandinsky_creativite', 0)), step=1, label='Créativité Kandinsky')
                            freeuv = gr.Checkbox(value=bool(CFG.get('freeuv', True)), label='Remplir les zones non vues (FreeUV)')
                        with gr.Accordion('Détails du visage', open=False):
                            DET = [('Contour des yeux calé sur les photos', 'paupieres'), ('Cils', 'cils'), ('Sourcils en bandes de poils', 'sourcils'), ('Bord interne des paupières (muqueuse) et film de larme', 'humide'), ('Cornée avec reflet (moteur GNM ; retire le reflet de la photo)', 'cornee'), ('Lèvres réalistes (ligne humide)', 'levres'), ('Cheveux en mèches (et fichier Groom pour Unreal ; environ 1 minute de plus)', 'groom')]
                            details = gr.CheckboxGroup(DET, value=[k for _, k in DET if CFG.get(k, True)], label='Poses sur le maillage, couches a cocher dans le studio')
                        with gr.Accordion('Photos du corps', open=False):
                            with gr.Group(visible=bool(CFG.get('corps'))) as corps_zone:
                                gr.Markdown('Choisis une ou plusieurs photos ou l on voit la personne en pied ou jusqu aux genoux, bras visibles. Sans choix, les photos de la tête servent. '
                                            'Proportions approximatives ; sous les habits, une sous-couche unie.')
                                corps_fich = gr.File(label='Photos du corps', file_count='multiple', file_types=['image'], type='filepath')
                                corps_chemins = gr.Textbox(label='ou chemins de photos du corps (un par ligne)', lines=2)
                            corps.change(lambda v: gr.update(visible=bool(v)), corps, corps_zone)
                    with gr.Column():
                        with gr.Accordion('Couleur de la texture', open=False):
                            coul_ph = gr.Radio([c[0] for c in COUL_PH], value=next((c[0] for c in COUL_PH if c[1] == CFG.get('couleur_photos', 'non')), COUL_PH[0][0]), label='Correction auto des photos (avant la texture)')
                            temp = gr.Slider(3000, 10000, value=6500, step=100, label='Blanc de la photo (K) : 6500 = inchange ; plus bas = photo trop chaude, on refroidit')
                            dominante = gr.Slider(0, 1, value=0, step=.05, label='Atténuer la dominante de couleur')
                            teinte = gr.Slider(-100, 100, value=0, step=5, label='Teinte vert (-) / magenta (+)')
                            saturation = gr.Slider(0, 2, value=1, step=.05, label='Saturation')
                            exposition = gr.Slider(-2, 2, value=0, step=.1, label='Exposition (IL)')
                            gamma_ = gr.Slider(.5, 2, value=1, step=.05, label='Gamma (tons moyens)')
                        with gr.Accordion('Sorties splats', open=False):
                            sharp = gr.Checkbox(value=bool(CFG.get('sharp')), label='Splats SHARP de la tête (cales sur FLAME)')
                            sharp_multi = gr.Checkbox(value=bool(CFG.get('sharp_multi')), label='SHARP sur toutes les photos (experimental : pas mieux sur nos essais, raccords visibles)')
                            sapiens_sp = gr.Checkbox(value=bool(CFG.get('splats_sapiens')), label='Splats Sapiens2 de la tête (cales sur FLAME) ; avec SHARP : splats hybrides (peau Sapiens2, cheveux, non vu FLAME)')
                            sap_pas = gr.Slider(1, 3, value=int(CFG.get('sapiens_pas', 2) or 2), step=1, label='Densité Sapiens2 : 1 = un splat par pixel (lourd), 2 = conseille, 3 = léger')
                            gnm_on = gr.Checkbox(value=bool(CFG.get('gnm')), label='Garder aussi la tête GNM d origine avec sa texture (couche du studio)')
                            yeux_m = gr.Checkbox(value=bool(CFG.get('yeux_maillage')), label='Yeux en maillage (globes FLAME colorés par la photo, peau sur maillage)')
                            coque = gr.Slider(0, 20, value=float(CFG.get('coque_cheveux_mm', 8)), step=1, label='Coque de cheveux sur le crâne, en mm (0 = sans) : couvre l’arrière de la tête')
                            optim_c = gr.Checkbox(value=bool(CFG.get('optim_couleur', True)), label='Optimiser la couleur des splats sur toutes les photos (gsplat, a partir de 2 photos)')
                            combler = gr.Checkbox(value=bool(CFG.get('combler')), label='Combler le non vu avec des points FLAME colorés par la texture')
                            conformer = gr.Slider(0, 1, value=float(CFG.get('sharp_conformer', .7)), step=.05, label='Conformer les splats a la tête FLAME (0 = relief seul corrige)')
                        with gr.Accordion('Autres', open=False):
                            cheveux = gr.Checkbox(value=bool(CFG.get('cheveux', True)), label='Cheveux dans la texture et le volume (Sapiens2)')
                            visionneuse = gr.Checkbox(value=False, label='Visionneuse HTML autonome a emporter (le studio 3D de l onglet Resultat la remplace)')
                            video = gr.Checkbox(value=False, label='Video qui tourne (lente, inutile pour verifier : le studio suffit)')
                            refaire = gr.Checkbox(value=False, label='Tout recalculer (ignorer les calculs déjà faits)')
                        with gr.Accordion('Mode expert', open=False):
                            gr.Markdown('Tous les réglages du moteur (config.json). Ils sont chargés en premier, les autres choix passent par-dessus.')
                            expert_on = gr.Checkbox(value=False, label='Appliquer ces réglages')
                            expert_json = gr.Code(value=AIDE_EXPERT, language='json', label='config')
                            gr.Button('Remettre les valeurs par défaut').click(lambda: AIDE_EXPERT, None, expert_json)
                with gr.Group(visible=False):      # l'ecran Export s'en charge ; garde pour les prereglages
                    formats = gr.CheckboxGroup(FORMATS, value=CFG.get('export') or [], label='Formats (dossier export/)')
                    unite = gr.Radio(['m', 'cm'], value=CFG.get('unite', 'm'), label='Unite (cm pour Unreal)')
                    with gr.Row():
                        ex_ = gr.Number(value=1, label='echelle x'); ey_ = gr.Number(value=1, label='echelle y'); ez_ = gr.Number(value=1, label='echelle z')
                    with gr.Row():
                        rx = gr.Number(value=0, label='rotation x (deg)'); ry = gr.Number(value=0, label='rotation y'); rz = gr.Number(value=0, label='rotation z')
                    with gr.Row():
                        tx = gr.Number(value=0, label='translation x (m)'); ty = gr.Number(value=0, label='translation y'); tz = gr.Number(value=0, label='translation z')
                    gr.Markdown("Repere : origine entre les yeux et la bouche, x a droite, y en haut, z vers l'avant (comme glTF). "
                                "La transformation s'applique au maillage et aux splats (covariances comprises).")
        with gr.Tab('2. Résultat', id='resultat') as t_res:
            studio = gr.HTML(VIDE)
            with gr.Accordion("Contrôler sur une photo qui n'a pas servi", open=False):
                with gr.Row(equal_height=False):
                    with gr.Column(scale=1):
                        gr.Markdown('De profil de préférence. Le contour réel du visage est comparé à la silhouette de la tête (écart en mm, plus petit = mieux).')
                        c_photo = gr.File(label='Photo de contrôle', file_types=['image'], type='filepath')
                        c_autres = gr.Dropdown(choices=tetes_existantes(), multiselect=True, label="Comparer avec d'autres têtes (même photo)")
                        c_go = gr.Button('Contrôler la tête affichée', variant='primary')
                    with gr.Column(scale=2):
                        c_img = gr.Image(label='Contours : photo (rouge) / tête (jaune)', type='filepath')
                        c_txt = gr.Markdown()
            with gr.Accordion('Mesures et rendus', open=False):
                rapport = gr.HTML()
                rendus = gr.Gallery(label='Rendus fixes', columns=2, height=320, visible=False)
                vid = gr.Video(label='Vidéo', visible=False)
        with gr.Tab('3. Export', id='export') as t_exp:
            studio_x = gr.HTML(VIDE)
            with gr.Accordion('Toutes les textures et tous les fichiers de la tête', open=False):
                fich = gr.File(label='Fichiers', file_count='multiple')
    def lire_journal(n):
        f = SORTIE / nettoie(n or '') / 'travail' / 'journal.txt'
        return f.read_text(encoding='utf-8', errors='replace')[-200000:] if n and f.exists() else 'pas de journal pour cette tête'
    lire.click(table_photos, [fichiers, chemins], [table, principale, manque]); fichiers.change(table_photos, [fichiers, chemins], [table, principale, manque]); tout_exif.click(focales_exif, table, table)
    c_go.click(controler, [courant, c_photo, c_autres], [c_img, c_txt])
    j_nom.change(lire_journal, j_nom, j_txt); j_maj.click(lire_journal, j_nom, j_txt)
    log.change(lambda t: next((l for l in reversed((t or '').splitlines()) if l.strip()), ''), log, etat)
    entrees = [nom, fichiers, chemins, table, principale, relief, mediane, forme_taille, nez, peau, texture, sr, kand, kand_cre, freeuv,
               temp, dominante, saturation, exposition, teinte, gamma_, sharp, sapiens_sp, combler, conformer, formats, ex_, ey_, ez_, rx, ry, rz,
               tx, ty, tz, unite, cheveux, corps, visionneuse, video, refaire, expert_on, expert_json, sharp_multi, coul_ph, sap_pas, optim_c, yeux_m, coque, gnm_on, moteur_forme, details, corps_fich, corps_chemins]
    PRESETS = {  # peau, texture, freeuv, sharp, sapiens_sp, combler, formats, unite, video
        'rapide': (False, '1024', True, False, False, False, ['glb'], 'm', False),
        'qualite': (True, 'auto', True, True, True, True, ['glb', 'splat'], 'm', False),
        'Unreal': (True, '4096', True, False, False, False, ['glb', 'usda'], 'cm', False),
        'splats': (True, '2048', True, True, True, True, ['splats_ply', 'splat'], 'm', False)}
    preset.change(lambda k: PRESETS.get(k, (gr.update(),) * 9), preset, [peau, texture, freeuv, sharp, sapiens_sp, combler, formats, unite, video])
    vues = [studio, fich, rapport, rendus, vid]
    reussi = lambda n, l: nettoie(n) if (l or '').rstrip().endswith('fini.') else None      # un echec laisse l'utilisateur sur l'ecran Photos, devant le journal
    neuve = gr.State(None)
    go.click(generer, entrees, [log, *vues]).then(reussi, [nom, log], neuve).then(lambda n, c: n or c, [neuve, courant], courant).then(resultat, courant, vues).then(lambda n: gr.update(selected='resultat') if n else gr.update(), neuve, onglets)
    stop.click(arreter, None, log)
    charge.input(lambda n: n, charge, courant).then(resultat, courant, vues).then(lambda: gr.update(selected='resultat'), None, onglets)
    t_exp.select(lambda n: cadre(n, 'export'), courant, studio_x); t_res.select(lambda n: cadre(n, 'resultat'), courant, studio)      # recharge : l'expression reglee d'un cote se retrouve de l'autre
    app.load(lambda: [gr.update(choices=tetes_existantes(), value=None)] * 2 + [gr.update(choices=tetes_existantes(), value=[])], None, [charge, j_nom, c_autres])

if __name__ == '__main__':
    Path(TMPG).mkdir(parents=True, exist_ok=True)
    app.queue(default_concurrency_limit=1).launch(server_name='127.0.0.1', server_port=int(sys.argv[1]) if len(sys.argv) > 1 else 7860,
                                                  share=False, css=CSS, inbrowser=False, footer_links=['settings'], allowed_paths=[str(SORTIE), str(PHOTOS)])
