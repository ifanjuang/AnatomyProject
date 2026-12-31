# Atelier 3D — des photos vers une tête et un corps en 3D

Code de l'atelier local : interface, enchaînement de la tête, corps, juges. Tout tourne sur le poste, aucune photo ne sort.
Prototype : les tailles sont relatives, rien n'est validé comme mesure métrique.

## Lancer

Avant ui.bat, installer et compiler [Atelier React](../../atelier/README.md). Le lanceur ouvre React et démarre les deux serveurs locaux.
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
| Enchaînement | `tete/tete.py`, `config.json`, aides dans `scripts/` |
| Forme | `gnm_fit.py`, `gnm_flame.py`, `forme_p3d.py`, `paupieres.py`, `nez_forme.py`, `nez_dos.py`, `visage_contour.py`, `menton.py`, `levres_forme.py`, `sapiens_forme.py` |
| Curseurs de forme | `zones.py` : une dose par zone (front, yeux, nez, lèvres, bas du visage), 100 % = correction calculée ; suivie par la vue 3D, le juge et les exports |
| Peau, yeux, cheveux | `peau_commune.py`, `peau_detail.py`, `bake_vue.py`, `iris_*.py`, `cils.py`, `groom.py`, `meches3d.py`, `coiffure.py` |
| Poils fins | `poils.py` (racines, sens, longueur et épaisseur par zone, couleur des cheveux ou des sourcils), `poils.js` (affichage) ; l'export en centimètres écrit aussi `<nom>_poils.abc`, un Groom pour Unreal, et les cartes de sens, densité et longueur (`poils_cartes.py`) |
| Matière du corps | `corps_peau.py` : rugosité, reflets et grain en 8192, tissu sur la sous-couche. couleur variée comprise. `grain_peau.png` et `grain_couleur.png` ne sont pas dans le dépôt (tirés d'un scan sous licence) : `corps_peau.py grain <dossier du scan>` les fabrique |
| Teint | `sang_melanine.py` (cartes de sang et de mélanine avec BioSkin, à cloner dans `BioSkin/src`), `teint.py` (fabrique et applique la table `teint_lut.bin`, export compris), `teint.js` (rougeur, bronzage, duvet, eau et sueur en direct, tête et corps ; ambiance contre-jour dans « Affichage ») |
| Corps | `corps_photos.py` (découpe Sapiens2 puis SAM-3D-Body), `corps_worker.py` (morphologie commune à plusieurs photos), `corps_construit.py` (raccord tête–corps, textures), `corps_stabilite.py` (écart des proportions d'une photo à l'autre), `corps_echelle.py` (taille du corps par rapport à la tête, mesurée sur les photos ; case « Taille du corps calée sur les photos »), `corps_commun.py` (tête verrouillée et corps réglés ensemble, taille cherchée par balayage ; `corps_echelle.py` sert de secours), `corps_silhouette.py` (pose et caméra réajustées au contour ; le calage de la forme n'est pas activé : sur des photos cachées il n'améliore pas le corps) |
| Juges | `juge.py` (face-alignment), `relief_juge.py` (Sapiens2), `juge_profondeur.py`, `profil_juge.py`, `controle_yeux.py` |
| Avatar photo (option) | `avatar_photo.py` : `avatar_flex.py` (FlexAvatar), puis `avatar_detail.py` (détail des photos) |
| Moteurs, paramètres et presets | `moteurs.py` (registre ; moteurs externes (visage, cheveux, corps, splats, vues) rangés à leur étape, dossiers d’installation réglables dans la page, presets personnels ; jamais exécutés ici) — fiche : [`docs/MOTEURS.md`](../../docs/MOTEURS.md) |
| Générations | `generations.py` : chaque calcul de splats ou de moteur externe a son dossier `splats/generations/<moteur>/` ; les 3 dernières réussites sont gardées, les plus anciennes effacées. Un échec laisse le résultat publié en place et le signale |
| Mesures de la personne | `mesures.py` (stature, masse, tours ; écart avec la hauteur du modèle, échelle de l’export) ; `sipp_client.py` (envoi à un SIPP 2.0 local) |
| Diagnostic du poste | `diagnostic.py` : carte, disque, pythons et chaque moteur externe, puis `--essai <tête> <moteur>` (durée, mémoire GPU, fichiers) ; rapport dans `<racine>/diagnostic/` |
| Erreurs et mémoire | vérification avant lancement, journal, libération GPU/RAM : `docs/ERREURS_ATELIER.md` à la racine |
| Banc de comparaison (tête) | `banc.py` : chaque sortie 3D sous la caméra d'une photo témoin, notée contre elle — fiche : [`docs/BANC.md`](../../docs/BANC.md) |
| Splats au choix | `splats_choix.py` (FlexAvatar, Sapiens2, SHARP, hybride, MATCH par `splats_match.py`), `sapiens_multi.py` (Sapiens2 sur toutes les photos, calées en bloc), `facelift_tete.py` (FaceLift : photo détourée, résultat posé sur la tête) |
| Ressemblance | `comparer_methodes.py` (chaque méthode rendue à l'angle de chaque photo, puis notée), `identite.py` (note de visage ArcFace ; poids `glintr100.onnx` à fournir, `TETE_ARCFACE`), `ressemblance.py` (sourcils, lèvres et rougeur contre les photos), `levres_teinte.py` (teinte des lèvres lue sur les photos ; coupée par défaut, sans gain mesuré) |
| Textures au choix, calques | `textures_choix.py`, `avatar_texture.py`, `calques.js` |
| Formes par zone, comparaison | `formes.py`, `zones.py`, `comparer.js`, `juge_auto.py` |
| Export | `export_tete.py`, `export_metahuman.py` |

Les versions génériques et testées du raccord et du menton sont dans `tools/head_body` et `tools/head_eyes`.

## Modèles Sapiens2

`tete/sapiens2_modeles.py` est le seul endroit qui choisit les modèles : pointmap, normales et segmentation en 5B (corps du réseau en bf16, têtes de sortie en float32, jusqu'à 16 Go, chargées l'une après l'autre), détourage en 1B faute de version 5B. Une tête calculée avec d'autres modèles est refaite au calcul suivant.

Mesuré sur 17 photos de cinq sujets : les normales 5B reconnaissent mieux la personne d'une photo à l'autre (12/17 contre 8/17) ; la pointmap 5B n'est pas meilleure que la 1B. Ces mesures datent d'avant le passage des têtes de sortie en float32 ; tout en bf16, la profondeur sortait en marches de 2 à 4 mm.

## Avatar photo

Deux sorties différentes, à ne pas mélanger :

| | Tête 3D | Avatar photo |
|---|---|---|
| Nature | maillage, textures nettoyées de leur lumière | nuage de points (splats) |
| Sert à | éclairer, animer, exporter vers Unreal ou MetaHuman | regarder, juger la ressemblance |
| Lumière | celle de la scène | celle des photos |

FlexAvatar travaille en 512 px. `avatar_detail.py` découpe ensuite les points du visage et y projette les photos, la principale d'abord, jusqu'à 2048 px. Une photo où la tête fait moins de 900 px est agrandie par super-résolution : ce détail-là est deviné. Tout ce que montre la photo principale est repris, une main sous le menton comprise.

**Agrandissement externe, au choix.** Créer un dossier `agrandissement/` dans la tête, puis lancer l’avatar photo : les photos d’entrée sont déposées dans `agrandissement/entrees/`. Les agrandir hors de l’atelier, ranger chaque résultat sous le même nom dans `agrandissement/sorties/`, relancer : il remplace le modèle ×4. Une image de proportions différentes ou trop éloignée de la photo est refusée. Exemple de modèle : [ID4.6_Upscale_lora](https://huggingface.co/Mayradai/ID4.6_Upscale_lora) (ComfyUI, Ideogram 4.6 dev, licence non commerciale). Son détail est inventé : il ne sert qu’à la texture, pas à la forme ni au contrôle de ressemblance. Non essayé avec ce modèle.

La page Photos propose le moteur de la forme et celui des splats (`splats_moteur` : `non`, `avatar`, `facelift`, `sapiens`, `sapiens1`, `sharp`, `match`) ; l'ancien `"avatar_photo": true` vaut `avatar`. Les splats se font aussi après coup, depuis le bouton Splats. L'avatar ne suit ni les curseurs de forme ni l'expression. Il empile beaucoup de points très transparents : la visionneuse l'affiche en 16 bits par couleur, un lecteur en 8 bits peut teinter la peau en rose ou en vert.

Attendu dans `Essais3D/` sous la racine des outils : `flexavatar/` (dépôt et poids FLEX-1), `lflex/` (paquets Python), `sam2/`, `dino/`, `flame_np/flame2020.npz`.

## Interface v3

- **Par zone, ou Expert** : une zone à la fois avec le réglage automatique, ou tous les réglages.
- **Toucher la tête** choisit la zone, glisser la tourne (`zones3d.js`). Les vignettes montrent chaque forme et son écart en couleur : orange dépasse, bleu rentre.
- **Annuler, Rétablir** (Ctrl+Z, Ctrl+Y) : forme, peau, maps et peinture. « Maintenir : avant » montre l'état précédent.
- **Versions** (`versions.py`) : une version complète est gardée avant chaque recalcul et avant chaque retour en arrière. Les cinq dernières automatiques restent, celles de l'utilisateur toujours. Un fichier identique n'est stocké qu'une fois.
- Un recalcul reprend les choix de forme et la peinture ; les splats sont à refaire, ou à retrouver dans la version.

## Aperçu PBR

Réglages dans **Affichage → Lumière**. Ils ne changent que l’aperçu, jamais les maps ni les exports.

- **Vue 3D (WebGL)** : préréglages « Studio », « Fenêtre latérale », « Extérieur » (décor reflété, tone mapping « Neutral », ombres) et « Actuel » (l’éclairage d’avant). Ils sont coupés en « Texture seule », « Forme seule », avec les splats, sur une photo superposée et avec la peau « photo », pour garder les couleurs de comparaison.
- **Mode WebGPU (peau)** : nouvel onglet, maillage seulement. Ajoute la diffusion selon la lumière et l’épaisseur, un second reflet, l’occlusion des creux lus dans la normal map et une diffusion en espace écran (profil de Burley). Pas de splats, de cheveux, d’iris réfractant, d’expressions ni de teint. Demande Chrome ou Edge avec WebGPU, et `web3d/three/build/three.webgpu.js` et `three.tsl.js` (r180 ou plus).

**Importer un modèle** (mode WebGPU) : `.glb`, `.gltf`, `.fbx` ou `.obj`, sélectionné avec ses textures. Le fichier reste dans le navigateur. Les textures séparées sont reconnues à leur nom (albedo, normal, rough, spec, sss) ; cocher « DirectX » pour une normal map d’Unreal. Un masque de peau (blanc = peau, nom contenant `mask` ou `sss`) remplace la reconnaissance par la couleur, qui peut se tromper (peau très foncée, vêtement beige) et se désactive. Les `.uasset` ne sont pas lisibles.

Les réglages par défaut n’ont été jugés sur aucune tête réelle : seul le bon fonctionnement a été vérifié, sur une tête synthétique.

## Méthodes au choix

**Forme (étape Visage).** Neuf zones : crâne, front, contour des yeux, nez, pommettes, joues, lèvres, mâchoire, menton. Chacune vient de notre forme, de GNM sans correction, de Sapiens2 ou de Pixel3DMM (calculé à la demande), avec un dosage et un fondu réglable en millimètres. Le contour des yeux ne prend jamais Pixel3DMM : ses paupières se décolleraient des globes GNM.

« Améliorer automatiquement » (`juge_auto.py`) essaie chaque source et chaque dosage sur les yeux, le nez, les lèvres et le menton. Un réglage n'est gardé que s'il est nettement meilleur, si aucun des juges suivis ne se dégrade et s'il améliore aussi une photo cachée au calcul. Il faut donc au moins deux photos à moins de 45° de la face. Notre forme a été calée avec MediaPipe : face-alignment est le juge indépendant.

« Comparer » montre deux formes sur la même tête : chacune a sa couleur, visible là où elle dépasse.

**Texture (étape Peau).** Notre albédo, photo principale, sans retouches, toutes les photos, FreeUV, avatar, ou un mélange de calques : mode (détail, couleur, teinte…), opacité, masque par zone ou peint au pinceau, sur la tête ou sur la texture dépliée. La texture et les maps cochées partent dans l'export. La texture normale n'est jamais modifiée. Un mélange est limité à 4096 px.

**Fusion de deux splats, en direct (Mélanger).** Chaque curseur agit tout de suite dans la vue : largeur, bord et douceur du dégradé, dose par zone du visage, relief, couleur. « Remplacer » met le second visage par-dessus, « adapter » déplace les points de la tête complète sans en ajouter. Un pinceau (ou une image en niveaux de gris) corrige le dégradé à la main. `fusion.js` et `splats_fusion.py` font le même calcul : ce qui est enregistré est ce qui est montré.

**Mélanger les formes (Mélanger, Mesh).** Une source et une dose par zone : nos formes ont toutes les 5 023 points de FLAME. Les corps n'ont pas la même topologie entre eux, ils ne se mélangent pas par curseur.

**Splats vers mesh (Convertir).** `splats_mesh.py`, en local, sans ComfyUI : densité, finesse et texture (2K à 8K) au choix. Dépliage continu (une grille enveloppe la tête, une seule couture, derrière) ou en îlots (plus fidèle dans les creux). Les cheveux deviennent une masse, la lumière des photos reste dans la texture. Demande l'environnement de Pixel3DMM (Open3D, scikit-image).

**Topologie propre, MHR ou MetaHuman (Convertir, « Clean topology »).** `topologie.py` pose la tête sur le maillage MHR de Meta (LOD0, `MHR/extract`) ou sur le gabarit MetaHuman (FBX exporté d'Unreal, dans `metahuman/`), sans changer ses sommets ni ses UV, puis refait les textures dans cet UV. Départ : la tête en mesh, ou des splats, dont les cheveux sont alors séparés et le crâne reconstitué (deviné sous les cheveux). Chaque correction se décoche.

| Fichier | Contenu |
|---|---|
| `albedo`, `base` | peau sans lumière ; photos projetées, avec leur lumière |
| `normal`, `displacement` | relief ; le déplacement est en 16 bits, gris moyen = 0, noir et blanc = -/+ 0,5 mm |
| `roughness`, `glossiness`, `specular`, `clearcoat` | glossiness = inverse de roughness ; clearcoat sur les lèvres et le bord des paupières |
| `direction` | sens des poils : rouge vers la droite, vert vers le haut, bleu = quantité |

Correctifs, les mêmes pour MHR et MetaHuman, cochés d'office (« Fixes ») :

| Option | Effet |
|---|---|
| `traits` | cils et mèches projetés sur la peau par une photo de côté |
| `ombres` | ombre des cheveux sur la peau |
| `teintes` | teint, lèvres et sourcils accordés aux photos |
| `paupieres` | contour des yeux et lèvres non tordus par les splats, fond de l’œil posé sur le globe, la peau ne prend plus la couleur du globe, iris dégagé, bosses du moteur lissées |
| `larmes` | film de larme et coin de l'œil fins |
| `cils` | cils de 8,5 à 11 mm en haut, 4,5 à 5,5 mm en bas |
| `cou` | bord du cou net et arrondi |
| `regard` | depuis des splats : les deux yeux regardent droit devant, au lieu de diverger |
| `cote` | grandes marques sombres vues d'un seul côté (ombre du nez, mèche), prises de l'autre côté. À décocher pour une grande tache de naissance |
| `implantation` | cheveux en mèches : les racines suivent le crâne converti et se posent sur la peau ; les mèches ne traversent plus la tête. Sans elle, ce sont les mèches de la tête d'origine |
| `proportions` | depuis des splats : la place des cheveux n'est prise que sur le cuir chevelu, 3 mm au plus. Sans elle, un nuage aplati rapetisse le crâne et décale les yeux |

Depuis des splats, la forme garde l'expression de la photo : le tour des yeux, la cornée, les cils et les sourcils sont refaits sur elle (`coin`, `paupiere`, `larme`, `cornee`, `cils`, `sourcils`, en `.glb`). Les cheveux en mèches restent ceux de la tête au repos.

« Preview the skin (WebGPU) » ouvre `pbr_webgpu.html?tete=<nom>&mesh=<mhr|metahuman>` : peau finale ou carte par carte, pièces à cocher. C'est un aperçu, pas le rendu d'Unreal.

Pores, petites cellules de la peau étirées selon les lignes de tension, plis des lèvres et sens des poils sont générés (`relief_peau.py`), pas lus sur la personne. MHR : les images sont le quart « tête » de l'atlas (`u_atlas = u_image × 0,5625`). Les flous passent sur le GPU. Le déplacement n'entre pas dans le GLB : le brancher à la main dans Unreal ou Blender.

Calques de peau (`peau_calques.py`) : `taches.png` porte seulement les taches de rousseur et grains de beauté (transparent ailleurs) ; l’option les retire aussi de la couleur. `visage_*.png` : gros plan du visage dans un UV plus serré, `uv_visage = (uv − [x, y]) / cote` avec les valeurs de `infos.json` (`visage`), v compté depuis le haut ; `visage_albedo` est sans taches, poser `visage_taches` par-dessus. Le détail de plus que la carte entière est généré. `sss_shallow`, `sss_mid`, `sss_deep` et `specular_2` sont déduits de l’albedo et de l’anatomie, pas mesurés. Le crâne, les oreilles et le cou que les photos ne montrent pas reprennent le teint du visage ; les poils ras suivent la carte de direction.

Carte d’épaisseur (`export_peau.py`) : `epaisseur.png`, 16 bits, noir = 0 mm, blanc = 30 mm ou plus. Par sommet, 96 rayons partent vers l’intérieur du maillage dans un cône ; on garde la moyenne des distances, sans les extrêmes. C’est l’épaisseur du maillage (oreilles, ailes du nez, lèvres, paupières), pas celle de la peau au-dessus de l’os. Elle règle `mh_scatter` et `sss_deep`.

Textures pour MetaHuman (topologie MetaHuman seulement), à importer avec `unreal_textures.py`, à lancer dans Unreal :

| Fichier | Rôle | Réglage Unreal |
|---|---|---|
| `albedo.png` | Basecolor | sRGB |
| `mh_normal.png` | Normal sans pores, vert inversé (DirectX) | Normalmap |
| `mh_cavity.png` | Cavity, blanc = peau à découvert | Masks, sans sRGB |
| `mh_srmf.png` | rouge specular, vert roughness, bleu metallic, alpha fuzz | Masks, sans sRGB |
| `mh_scatter.png` | 512 px, blanc = diffusion forte ; aussi pour l’entrée Opacity d’un Subsurface Profile | Masks, sans sRGB |
| `mh_pores_normal.png`, `mh_pores_masque.png` | carré de 20 mm qui se répète | Normalmap / Masks |

MetaHuman Creator accepte les trois premières (Texture & Material Overrides) ; les autres servent à un matériau à soi. L’option « raccord naturel » fond le bord des photos et la lisière des cheveux, et ramène roughness et specular dans des valeurs de peau.

**Splats (bouton Splats, en haut de la vue).** Un moteur, un preset puis ses paramètres ; le maillage ne change pas. FlexAvatar est la plus fidèle de côté. Les moteurs externes écrivent à part, sans calage sur la tête, sauf FaceLift (tête complète depuis une seule photo). Sapiens2 réunit par défaut toutes les photos, chacune calée en bloc ; ses corrections se décochent une à une, même hors mode Expert. « Mesurer la ressemblance » note chaque méthode contre les photos : une photo utilisée par la méthode l'avantage.

MATCH attend en plus, dans `Essais3D/` : `match/` (dépôt et poids), `libs/`, `flame_gabarit.npy`. Son réseau utilise son propre Sapiens 1B.

## À fournir soi-même

Absents du dépôt : poids des modèles (FLAME, GNM, Pixel3DMM, Sapiens2, SAM-3D-Body, SAFE-Hair, face-alignment…), leurs environnements Python,
et les données qui en sont tirées. Les placer dans `Face3D/tete/` sous la racine des outils (variable `TETE_DONNEES` pour un autre dossier) : elles servent alors à toutes les versions installées. Un fichier posé dans `tete/`, à côté du code, passe avant. Les photos déposées et les réglages de chaque tête vont de même dans `Face3D/ui_photos/` (variable `TETE_PHOTOS`). Sans `gnm_mp.npz`, la correspondance GNM → FLAME est refaite moins précise, le journal le signale :

| Fichier | Origine |
|---|---|
| `gnm_mp.npz`, `gnm_flame_corr.npz` | correspondance GNM → FLAME, `gnm_flame.py` |
| `gnm_udim.npz` | UV du modèle GNM |
| `flame_regions.npz` | zones du maillage FLAME |
| `mhr_lod1_uv.npz`, `mhr_lod1_faces.npy` | faces et UV du corps MHR |
| `grain_peau.png`, `grain_couleur.png` | `corps_peau.py grain`, facultatifs |
| `teint_yeux.png` | `teint.py fabrique` |
| `iris_refs/cartes.npz` | `iris_refs.py` à partir des huit [images d'iris de référence](tete/iris_refs/README.md) |

Un outil externe demande un correctif, à poser avec `git apply` dans son dossier : `correctifs/pixel3dmm_focale_imposee.patch` (focale imposée par l'atelier).

Ne jamais ajouter de photo de personne, de sortie ni de carte de texture d'une personne : le `.gitignore` du dossier les écarte.


## Extension des moteurs — qualification (non activée)

FLEX-1 reste la référence de non-régression jusqu'à qualification de FlexAvatar++.
Les moteurs ci-dessous sont des candidats à qualifier. CAP4D dispose depuis #40 d'un lanceur externe dans moteurs.py, non validé sur GPU ; ne pas le dupliquer.

| Moteur | Source | Entrée | Qualification |
|---|---|---|---|
| FlexAvatar++ | https://pengc02.github.io/flexavatarpp/ | portrait | attendre code et poids officiels |
| GTAvatar | https://github.com/KelianB/GTAvatar | vidéo monoculaire | démo Linux/WSL2, licences FLAME et rasteriseur, export UV/G-buffer |
| CAP4D | https://github.com/felixtaubner/cap4d | photos ou vidéo | Python 3.10 isolé, Pixel3DMM, FLAME2023, export animation PLY |
| PhysHead | https://github.com/bernakabadayi/physhead | vidéos multivues | vérifier composants, poids, licences, bindings visage/cheveux |

GTAvatar, PERSONA, Disco4D et SPARK ont un lanceur à l’essai (à la demande du maître d’œuvre), jamais exécuté avec le vrai moteur : ils ne sont ni qualifiés ni calés sur la tête. Détail dans `docs/MOTEURS.md`.

### Critères d'activation
- Épingler les commits et empreintes des poids, vérifier les licences avant installation.
- Environnements isolés hors Git ; aucune photo, texture personnelle ou sortie dans Git.
- Tester les démos officielles puis les mêmes entrées que les moteurs existants, lorsque compatibles.
- Mesurer VRAM (budget 24 Gio), temps, fidélité sur vues cachées, stabilité temporelle et provenance des zones synthétisées.
- Préserver les données natives : UV, matériaux, repères, unités, liaisons maillage/gaussiennes et animation. Ne pas réduire les GS texturés à un PLY RGB en prétendant conserver le PBR.
- Export vers UE uniquement ; aucun calcul de reconstruction dans le viewer.
- Ajouter les adaptateurs et tests avant de rendre les moteurs sélectionnables ; aucune substitution silencieuse par FLEX-1.


## Correctifs par moteur — protocole R&D proposé

Réutiliser le registre `tete/moteurs.py`, les réglages par sujet, les presets, les versions, les masques et les juges existants. Ne pas déplacer les modules actuels ni créer un second registre de moteurs. Distinguer les patches de dépendances des corrections de résultats.

- Chaque moteur/version possède son catalogue propre, issu de défauts reproduits sur ses sorties natives. Aucun correctif générique obligatoire, aucune activation par défaut sans qualification. Les correctifs existants conservent leur comportement et leurs paramètres jusqu'à migration testée.
- Baseline immuable : entrée, caméra, paramètres natifs, version/poids, représentation, unités, repère, couverture, provenance et empreintes des sorties. Les données privées restent hors Git.
- Pour chaque défaut : observation, hypothèse, références vérifiées, opérateur candidat, domaine compatible, paramètres et bornes, dépendances, coût, preuves et limites. Statuts distincts : hypothèse, implémenté, testé CPU, testé GPU, qualifié sur vues indépendantes.
- Comparer natif, correctif isolé, combinaisons et ablation sur plusieurs sujets. Verrouiller les caméras fiables ; séparer les vues utilisées des vues témoins réelles. Mesurer fidélité, géométrie, couverture, stabilité et VRAM selon la représentation ; ne pas récompenser une vue synthétique comme observation indépendante.
- Ne pas imposer de taille, densité, topologie, UV ou nombre de points identiques. Recalage rigide puis échelle documentée ; déformation locale facultative. Préserver les données natives et distinguer l'alignement d'une amélioration morphologique.
- Correctifs post-génération : définir pour chacun la sémantique de l'intensité, les masques, les dépendances et le mode live / recalcul local / recalcul complet. Zéro restitue la référence de l'étape ; désactiver tous les correctifs restitue le natif. Aucun mélange générique de sorties incompatibles. Transporter covariance, normales et bindings lorsque la déformation l'exige.
- Cache indexé par entrée, version, paramètres et dépendances ; invalider les descendants seulement. Prévisualisation et résultat final distingués ; ne jamais exporter un aperçu périmé. Budget 24 Gio à mesurer, géométrie FP32.
- Les opérateurs communs sont réutilisables mais les profils et preuves restent spécifiques au moteur. Les moteurs vidéo-only ne reçoivent pas de correctifs 3D sans export approprié.
- Premier lot : inventorier les correctifs SHARP et Sapiens2 existants, conserver les CLI, établir les baselines et tester l'édition non destructive sur un opérateur à correspondances stables. Ensuite FLEX-1, MATCH et GNM ; nouveaux moteurs après exécution native réelle. CAP4D : qualifier le lanceur existant. GTAvatar, PhysHead et FlexAvatar++ : vérifier les sources avant adaptateur.
- Unreal reçoit les résultats et métadonnées validés ; pas de reconstruction dans le viewer.

Ce protocole est une spécification, pas une preuve d'implémentation ou de qualification.

## Coiffures Daz (ou autres cartes) dans la bibliothèque

```text
python tete/coiffure_daz.py cheveux.obj --tete figure.obj --paires paires.txt
```

Exporter la coiffure en OBJ **en quadrilatères**. `paires.txt` (au moins quatre lignes « sommet_tête sommet_head_model ») pose la figure sur le crâne de la bibliothèque. La coiffure apparaît ensuite dans la liste, teintée d’après les photos ; la couleur et la transparence des cartes ne sont pas reprises. À lancer avec le Python qui a `numpy`, `scipy` et `opencv`, `ATELIER_RACINE` renseigné. Les fichiers Daz et leur conversion restent sur le poste. Essayé sur des bandes synthétiques seulement.

## Corps Anny (étape Corps)

Troisième moteur de corps, à côté de SAM-3D-Body et GNM Body : onze curseurs (genre, âge en années à partir de 18, musculature, poids, taille, proportions, poitrine, fermeté, trois origines). De 0 à 1 : plage du modèle ; de -0,5 à 1,5 : extrapolation. Bouton « Installer Anny » au premier usage (environnement séparé `<ATELIER_RACINE>/Engines/anny/venv`, PyTorch CPU, environ 1,5 Go). La stature saisie dans les mesures l’emporte sur le curseur « Taille ». Corps nu gris posé sous la tête, jonction non fondue, sans habits, texture ni export MetaHuman. Code Apache 2.0, données CC0 (Naver).

## Conversion (dernière étape)

La tête issue des photos est posée sur un corps Anny avec un squelette au choix (Anny 104 os, Mixamo 52, moteur de jeu 53 ; mêmes sommets et mêmes noms d'os qu'Anny fournit) : `conversion/personne_anny.glb`, `.obj`, `albedo.png`, `conversion.json` (écart mesuré sur le visage). Onze curseurs de corps et douze retouches de visage ; la ressemblance est un déplacement ajouté après les curseurs. Réutilise le rig, les poids et les réglages locaux d'Anny, `head_body/daz_morph.py` (recalage) et `head_body/texture_transfer.py`. Demande Anny installé et une tête déjà générée. « Aperçu avec poses d’essai » ouvre le résultat dans un onglet (bras, jambe, tête, squelette visible) ; `personne_anny.zip` regroupe les fichiers et une note.

**Cou et proportions.** À l'étape Corps, le cou de GNM Body et d'Anny est raccordé à la tête (`raccord_cou.py`). La proportion tête-corps vient des photos en pied si un corps SAM-3D-Body a déjà été fabriqué avec, sinon du modèle de corps. La conversion garde cette proportion à la stature demandée.

**Sortie MetaHuman (UE 5.9).** Déposer dans `<racine de l’atelier>/metahuman/` le FBX d’un maillage MetaHuman exporté d’Unreal (corps complet, ou corps et tête séparés). La conversion pose alors ce gabarit sur la personne sans changer ses sommets ni ses UV, et écrit `mhc_corps.glb`, `mhc_tete.glb` (plus `.obj`) et `mhc_tete_albedo.png`. Dans MetaHuman Creator : importer les GLB en maillages statiques, « From Template », cocher « Match Vertices by UVs ». Les yeux, les dents et les cils restent ceux de MetaHuman. Le gabarit est un fichier Epic : il reste sur le poste, jamais dans ce dépôt. Avec plusieurs FBX, le maillage le plus détaillé de chaque partie est retenu.

Essayé sur un gabarit corps complet (corps 30 455 sommets, tête 11 977) avec une tête de substitution : écart médian 0,12 mm sur le corps et 0,37 mm sur la tête. La bouche est calée sur des repères de lèvres (ligne de contact, commissures, sommets) et les paupières sur le bord de l’ouverture de l’œil : la personne doit avoir la bouche fermée et les yeux ouverts. L’import dans Unreal n’est pas vérifié, et la tête attendue par « From Template » est à confirmer (le gabarit de tête complet compte 24 049 sommets).

Limites : essayé avec une tête GNM de substitution pour les mesures ci-dessus ; corps en gris uni (mannequin), raccord visible au cou ; quatre influences d'os par sommet ; pas d'IK dans le fichier (à régler dans Unreal ou Blender) ; cheveux, cils et cartes PBR non convertis.

## Peau, matières, splats seuls

- **Maillage ou Splats** : le choix est en haut de la colonne. Les réglages d'un moteur s'ouvrent juste sous lui, améliorations comprises ; une génération précédente peut être réaffichée ou servir de base de réglages. Les couches du maillage et celles des splats sont séparées, par moteur.
- **Splats seuls** : à l'étape Photos, « Mesh : aucun », puis un ou plusieurs moteurs (`splats_moteur`, `splats_plus`). FaceLift seul se passe de caméra (1 à 2 min). Les autres calculent d'abord caméra, cartes Sapiens2 et forme rapide (environ 4 min pour une photo), sans texture ni cheveux. L'hybride demande un mesh.
- **Réglages à la création** (`splats_reglages`) : chaque moteur coché a ses presets et ses paramètres ; seuls les écarts avec le départ sont gardés.
- **Autres sorties de forme** (`mesh_plus`) : Face Anything, PSHuman, VGGTFace... calculés à part, sans remplacer le mesh de la tête.
- **Nuages non calés** (`nuage_libre.py`) : les moteurs externes à sortie splats sont rangés avec les splats, mis à taille d'après leur encombrement, et se tournent par quarts de tour. Ce placement est une estimation.
- **Déjà calculé** (`deja.py`) : cartes et rendus visibles pendant un calcul, après un arrêt ou un échec ; les personnes inachevées sont dans la liste, avec « Finir seulement les splats ».
- **Sections** : Photos, Générer (splats, mesh du visage, mesh du corps), Corriger, Mélanger, Skins, Convertir, Exporter. Le bouton « Moteurs » liste les moteurs, leur état, installation, mise à jour, dépendances, retrait et retour (`gestion.py`).
- **Photos** (`photos_outils.py`) : images tirées d'une vidéo, fond caché, agrandissement par un ComfyUI local, essai de focale (un seul nuage SHARP natif pour la valeur choisie ; vue interactive Spark, aucun rendu JPEG pré-calculé). La photo déposée n'est jamais modifiée.
- **Agrandir** (`agrandir.py`) : modèles d'agrandissement (SeedVR2, Kandinsky, 4xFaceUpDAT, 4xFaceUpSharpDAT…) ou redessin par tuiles (FLUX 3 Klein, FIBO 2, Ideogram 4.6). Découpe, raccord et couleurs sont faits ici : seuls les nœuds de base de ComfyUI servent au redessin. Les images d'une orbite sont agrandies ensemble par SeedVR2, à demi-force. Un ComfyUI à part est démarré puis arrêté : celui de l'utilisateur n'a pas besoin d'être ouvert. Le détail ajouté est deviné.
- **Orbites** (`orbite360.py`) : trois styles, chacun avec son LoRA et sa consigne : `orb360`, `fige` (photo au début et à la fin), `face_dos` (vraie photo de dos au demi-tour).
- **Mélanger** : `splats_fusion.py` (remplacer le visage, ou adapter les points, avec une dose par zone), `splats_net.py` (vues agrandies puis remises dans le nuage : détail deviné), `splats_corps.py` (tête en splats sur le corps).
- **Analyse** (`analyse.py`, `sam3_local.py`, `analyse_reperes.py`) : photos ou vidéos, sans créer de tête. SAM 3.1 (mots en anglais), zones, détourage, profondeur et normales Sapiens2, Depth Pro 2, repères MediaPipe. « Courbure » (`courbure.py`) : bombé ou creux d'après les normales, sans effet de l'orientation du corps ; bords rasants écartés. « Sol et caméra » (`scene.py`) : sol quadrillé, hauteur et trajet de l'appareil, personne écartée ; caméra automatique, fixe (toutes les images sont cumulées pour trouver le sol, et un mouvement du décor est signalé) ou en mouvement ; l'appareil doit être tenu à peu près droit ; un plan que le corps traverse n'est pas pris pour le sol, mais une table peut encore l'être si rien ne descend plus bas (signalé sous 0,8 m). Sorties : images ou `.mp4`, tableaux `.csv`, données `.npz` au choix. 300 images au plus par vidéo ; chaque image est analysée seule, seuls les masques SAM et la caméra sont suivis. Les mètres sont estimés, pas mesurés. Poids : clés `SAM3` et `CLIP_VOCAB` de `chemins.py`.
- **Vue divisée** (`division.js`) : menu de vue, « Diviser » gauche et droite ou haut et bas. Chaque moitié a son style (rendu, forme seule, texture seule, arêtes, ou un moteur de splats) et, pour le mesh, ses éléments à montrer ou cacher ; la caméra est commune. « Même vue » superpose les deux au même endroit, avec une ligne de partage à glisser. La photo ne se superpose pas dans une moitié.
- **Zoom sur la photo** : en superposition, rideau ou côte à côte, molette ou deux doigts pour zoomer, glisser pour déplacer, double clic pour revenir ; photo et 3D restent calées.
- **Focale** : lue dans l'EXIF ou saisie en mm, toujours ramenée au plein format quel que soit le capteur.
- **Préréglages et cartes affichées** (étape Peau) : les vignettes du haut choisissent la base ; en bas, chaque carte de la peau, des yeux, des cils, des sourcils et du bord des paupières se remplace (générée, matière par défaut, image fournie), se mélange et se dose (intensité, gamma, saturation). Une image fournie doit suivre le dépliage du modèle. `matieres.js` à l'écran, `matieres.py` à l'export.
- **Peau du corps** : raccord automatique des couleurs sur le cou ou le visage, `corps_accord.py`.
- **Eau** : film, gouttes et coulures, à l'écran seulement. `eau.png` est dessinée au premier affichage par `eau.py` ; `eau.py gouttes.png coulures.png` la refait d'après deux images répétables.
- **Corps GNM ou Anny** : la tête est posée au repos, comme dans le studio. Un corps raccordé avant cette correction décale les cils et les larmes d'environ 2 mm : refaire le corps.
- Une installation copiée hors du dépôt a besoin de `tools/head_body` à côté du dossier qui contient `tete`.

### Analyse vidéo — iRBSM et Local iRBSM

Dans le générateur, ouvrir **Analyse**, ajouter une vidéo et choisir un ou deux modèles.
Chaque calcul utilise la vidéo entière (30 vues par défaut), indépendamment des réglages
des analyses image par image. Une fenêtre sur le poste de calcul demande six repères
dans cet ordre — fourchette sternale, nombril, mamelons gauche puis droit, processus
coracoïdes gauche puis droit (côtés de la personne filmée). Valider avec Entrée.
Les deux modèles partagent la préparation VGGSfM et le nuage aligné. Le global utilise
les quatre premiers repères en CSV. Chaque résultat est un maillage PLY téléchargeable
sans intégration automatique à la tête. Une copie annotée de la vue de référence
est conservée avec les résultats pour vérifier les six repères manuels.

La grille 3D propose 128³, 256³ (défaut), 384³ et 512³. Les grandes grilles demandent
plus de mémoire. Local iRBSM propose aussi Metrical (0 pour une échelle estimée,
ou distance mesurée entre les mamelons en mm) et Colorize (couleurs par sommet
dans le PLY à partir des vues vidéo). Ces deux options sont désactivées par défaut.

Installer séparément le code et les poids selon les instructions des auteurs (code MIT).
Configurer avant de lancer Atelier avec des chemins absolus.

- [local-irbsm](https://github.com/mweiherer/local-irbsm) pour les deux méthodes.
  Définir TETE_LIRBSM (dépôt) et TETE_LIRBSM_PYTHON (exécutable).
  Installer VGGSfM selon la section Surface Reconstruction From Video, avec Conda
  dans le PATH et son environnement vggsfm_tmp. Pour liRBSM prévoir checkpoints/lirbsm_576.pth.
- [irbsm](https://github.com/mweiherer/irbsm) pour le modèle global.
  Définir TETE_IRBSM et TETE_IRBSM_PYTHON et prévoir checkpoints/irbsm_256.pth.

Les contrôles de présence ne vérifient ni les paquets des environnements externes
ni la mémoire CUDA. Précharger les poids VGGSfM avant un usage hors ligne.


### Essai de focale : contrat caméra et aperçu

- Un essai manuel ou EXIF utilise la photo entière orientée, et une seule inférence SHARP. Valeur physique × facteur de capteur = mm équivalents plein format ; pixels = mm équiv. × diagonale image / 43,27. L'essai automatique estime avec Depth Pro 2 (grand côté 1536), tandis que la génération automatique utilise RealDenseFace : verrouiller la valeur de l'essai si l'on souhaite imposer la même hypothèse.
- L'aperçu interactif SPLAT (32 octets par gaussienne) conserve les centres, les orientations et les échelles natifs en caméra OpenCV, avec quantification couleur/quaternion d'affichage. Aucun recadrage de tête, aucun calage FLAME, aucun raster gsplat hors écran. Le pivot d'orbite est estimé et n'est pas une mesure. Les essais explicites identiques réutilisent le cache si la photo, le décor, les scripts et le checkpoint local sont inchangés (signature de métadonnées). Les essais obsolètes ne sont pas présentés comme la nouvelle valeur.
- Générer expose les réglages caméra par photo, les conserve pour les moteurs autonomes sans prétendre les y imposer et montre la dernière focale RDF. GNM et SHARP final reprennent une caméra du pipeline ; Pixel3DMM estime une caméra dans son propre recadrage carré. Le modèle et la fidélité réelle doivent encore être comparés sur GPU.
- Un recadrage futur doit conserver la transformation image : si le rectangle est (x0,y0,w,h), K_crop = A K avec translation (-x0,-y0), puis mise à l'échelle si nécessaire. Sans redimensionnement, fx/fy ne changent pas ; la focale équivalente relative au nouveau cadre augmente. SHARP scalaire centré ne peut pas représenter directement un point principal décentré ; privilégier un recadrage centré, ou padding/calibration explicite. Aucun recadrage utilisateur n'est implémenté dans cette PR.

### Navigation et génération ciblée

Photos conserve les sources, focales et raccourcis one-shot (SHARP natif, mesh GNM, mesh Pixel3DMM). Analyser est indépendant et rassemble les cartes et leurs résultats. Générer conserve le même menu avant et après calcul : Splats ou Mesh, un moteur par défaut ; activer Génération multiple pour demander plusieurs sorties. Corriger conserve les outils de recalage, notamment SHARP posé sur la tête. Une création réussie ne change pas automatiquement de section.

Voir [l'audit des dépendances des générateurs](../../docs/ATELIER_3D_GENERATEURS.md). SHARP natif ne lance ni GNM, ni Sapiens2, ni Depth Pro 2 ; en mode automatique il utilise l'EXIF fiable, sinon une hypothèse explicite de 35 mm équiv. 

Photos → Recadrer : nouveau fichier PNG, rectangle centré sur l'ancien cadre, aucune interpolation. La focale optique ne change pas ; la focale équivalente du cadre est recalculée par le rapport des diagonales, à partir de la saisie ou de l'EXIF fiable (ou d'un essai déjà calculé). Si la focale d'origine est inconnue, la renseigner ou la tester d'abord. Le centre est verrouillé pour ne pas introduire une caméra décentrée incompatible avec le SHARP scalaire. Le fichier précédent reste disponible avec Annuler le crop.

### Repère commun GNM, MHR et corrections d'échelle

Le studio recale le GNM brut sur les sommets homologues FLAME de la tête au repos par une similitude (rotation propre, translation et échelle uniforme), puis réutilise ses textures sans les recalculer. Le cache `gnm_aligne.glb` est distinct du GLB brut et accompagné de mesures de résidu ; un recalage incohérent est refusé. MHR/MetaHuman utilisent le même repère de la tête au repos même lorsque la source est un nuage de splats. Les anciennes conversions depuis les splats peuvent être remises dans ce repère sans retoucher les UV si la caméra de référence n'a pas changé ; sinon une nouvelle conversion est nécessaire.

Corriger → Échelle de la tête : axes X (largeur), Y (hauteur), Z (profondeur), pivot commun au centre du volume crânien de référence (plan sagittal, axe X = 0). Le déplacement compensatoire conserve exactement le pivot. Valeurs indépendantes ou liées, limites provisoires 0,5 à 1,5, remise à 1. La transformation est enregistrée dans les réglages du studio, commune aux couches, y compris au corps présent ; l'export standard reprend ces facteurs. Elle ne modifie ni les données sources, ni la caméra de contrôle photo, ni les fichiers de conversion spécialisés déjà générés.


### Densité des poils

Peau → Poils : la densité générale (0–200 %, 100 % par défaut) multiplie les réglages indépendants visage, bras/cou et jambes. La sélection est stable et plafonnée au nombre de racines disponible ; aucune génération supplémentaire ni modification de longueur. La même sélection est utilisée dans le Groom Alembic et ses cartes de sens, densité et longueur à l'export Unreal.
