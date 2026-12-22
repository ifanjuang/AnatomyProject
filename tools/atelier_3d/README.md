# Atelier 3D — des photos vers une tête et un corps en 3D

Code de l'atelier local : interface, enchaînement de la tête, corps, juges. Tout tourne sur le poste, aucune photo ne sort.
Prototype : les tailles sont relatives, rien n'est validé comme mesure métrique.

## Lancer

```bat
set ATELIER_RACINE=D:\outils
ui.bat
tete.bat <nom> photo1.jpg photo2.jpg --peau
```

`ATELIER_RACINE` est le dossier qui contient les outils externes, les modèles et les sorties. `tete/chemins.py` liste les emplacements ;
`TETE_<CLE>` en remplace un seul (`TETE_WORKER_PYTHON`, `TETE_SORTIE`, `TETE_VCVARS`, `TETE_CUDA`, …).

## Contenu

| Partie | Fichiers |
|---|---|
| Interface HTML | `tete/atelier.py`, `.js`, `.css`, `.html` ; visionneuse `studio.html`, `studio_serveur.py` |
| Ancienne interface Gradio | `tete/ui_tete.py` |
| Enchaînement | `tete/tete.py`, `config.json`, aides dans `scripts/` |
| Forme | `gnm_fit.py`, `gnm_flame.py`, `forme_p3d.py`, `paupieres.py`, `nez_forme.py`, `nez_dos.py`, `visage_contour.py`, `menton.py`, `levres_forme.py`, `sapiens_forme.py` |
| Curseurs de forme | `zones.py` : une dose par zone (front, yeux, nez, lèvres, bas du visage), 100 % = correction calculée ; suivie par la vue 3D, le juge et les exports |
| Peau, yeux, cheveux | `peau_commune.py`, `peau_detail.py`, `bake_vue.py`, `iris_*.py`, `cils.py`, `groom.py`, `meches3d.py`, `coiffure.py` |
| Corps | `corps_photos.py` (découpe Sapiens2 puis SAM-3D-Body), `corps_worker.py` (morphologie commune à plusieurs photos), `corps_construit.py` (raccord tête–corps, textures), `corps_stabilite.py` (écart des proportions d'une photo à l'autre) |
| Juges | `juge.py` (face-alignment), `relief_juge.py` (Sapiens2), `juge_profondeur.py`, `profil_juge.py`, `controle_yeux.py` |
| Export | `export_tete.py`, `export_metahuman.py` |

Les versions génériques et testées du raccord et du menton sont dans `tools/head_body` et `tools/head_eyes`.

## Modèles Sapiens2

`tete/sapiens2_modeles.py` est le seul endroit qui choisit les modèles : pointmap, normales et segmentation en 5B (corps du réseau en bf16, têtes de sortie en float32, jusqu'à 16 Go, chargées l'une après l'autre), détourage en 1B faute de version 5B. Une tête calculée avec d'autres modèles est refaite au calcul suivant.

Mesuré sur 17 photos de cinq sujets : les normales 5B reconnaissent mieux la personne d'une photo à l'autre (12/17 contre 8/17) ; la pointmap 5B n'est pas meilleure que la 1B. Ces mesures datent d'avant le passage des têtes de sortie en float32 ; tout en bf16, la profondeur sortait en marches de 2 à 4 mm.

## À fournir soi-même

Absents du dépôt : poids des modèles (FLAME, GNM, Pixel3DMM, Sapiens2, SAM-3D-Body, SAFE-Hair, face-alignment…), leurs environnements Python,
et les données qui en sont tirées, à placer dans `tete/` :

| Fichier | Origine |
|---|---|
| `gnm_mp.npz`, `gnm_flame_corr.npz` | correspondance GNM → FLAME, `gnm_flame.py` |
| `gnm_udim.npz` | UV du modèle GNM |
| `flame_regions.npz` | zones du maillage FLAME |
| `mhr_lod1_uv.npz` | faces et UV du corps MHR |
| `iris_refs/cartes.npz` | `iris_refs.py` à partir des huit photos d'iris |

Deux outils externes demandent un correctif, à poser avec `git apply` dans leur dossier : `correctifs/pixel3dmm_focale_imposee.patch` (focale imposée par l'atelier) et `correctifs/deep_mvlm_numpy_recent.patch`.

Ne jamais ajouter de photo de personne, de sortie ni de carte de texture d'une personne : le `.gitignore` du dossier les écarte.
