# Méthodes du dépôt : entrées, sorties, limites et mesures

État au 24 décembre 2026. Établi depuis le code et les notes du dépôt ; les valeurs mesurées sont reprises des documents cités, pas remesurées, sauf les tests automatisés (relancés sur CPU ce jour). Les drapeaux de qualification (`metric_validated`, `independent_view_validated`, `geometry_published`, `F_ready`) restent à `false` pour tout.

**Entrée** — *Mono* : une seule photo, exclusivement. *Mono+* : une photo suffit, d’autres sont utilisées. *Multi* : plusieurs vues obligatoires.
**Exécution** — *Réel* : essai consigné sur données réelles. *Synthétique* : données fabriquées ou modèle remplacé. *Jamais* : aucun essai consigné.

## 1. Méthodes

### Splats (GS) et nuages de points

| Méthode | Entrée | Scripts principaux | Sorties | Exécution |
|---|---|---|---|---|
| SHARP natif | Mono | `generation/sharp2` : `engine.py`, `pipeline.py`, menu *Prepare* | PLY 3DGS | Réel |
| Depth Pro 2 → Direct GS | Mono | `engine.py`, `direct_gs.py` | PLY 3DGS | Réel |
| SHARP + DP2 (*Enhanced*) | Mono | `engine.py`, `sharp_metric_grade.py`, `fusion.py` | PLY, rapport géométrique | Réel |
| Sapiens XYZ natif / DP2 Z+K | Mono | `qualify_native_surfaces.py`, `direct_xyz.py` | PLY SH0, UV par GS, normales | Réel (pilote) |
| Affinage HD et topologie | Mono | `refine_direct.py`, `refine_surface.py`, `refine_topology.py` | PLY révisé, original conservé | Tests CUDA, pas de validation photo |
| Vues multiples VGGT-Ω + RoMa-Ω + pycolmap | Multi | `multiview_pipeline.py`, `vggt_worker.py`, `roma_worker.py` | PLY, export COLMAP | Pas d’essai réel consigné |
| Splat vidéo / photos autour / 360 (Nerfstudio) | Multi | `tools/splats_multivues/gs_multivues.py` | COLMAP, PLY | Synthétique (commandes simulées) |
| Splats de tête (peau sur maillage) | Mono+ (2 photos pour juger) | `tools/atelier_3d/tete` : `splats_choix.py`, `sharp_tete.py`, `sapiens_splats.py`, `splats_hybride.py`, `optim_splats.py` | `splats_ply`, `.splat` | Réel (3 sujets) |
| Avatar photo FlexAvatar | Mono+ | `avatar_photo.py`, `avatar_flex.py`, `avatar_detail.py` | Splats seuls, lumière des photos | Réel |
| Splats MATCH | Mono+ (option miroir) | `splats_match.py` | `tete_match.ply` | Pas de mesure consignée |

### Maillages et textures

| Méthode | Entrée | Scripts principaux | Sorties | Exécution |
|---|---|---|---|---|
| Atelier, tête (FLAME / GNM / Pixel3DMM + corrections) | Mono+ | `tete.py`, `atelier.py`, `gnm_fit.py`, `export_tete.py`, `tools/head_eyes` | OBJ, PLY, GLB, USDA ; albedo, normal, roughness, specular, SSS ; groom `.abc`, cartes de cheveux ; `<nom>_camera.json` | Réel (4–5 sujets) |
| Atelier, corps (SAM 3D Body → MHR) | Mono+ (morphologie commune à plusieurs photos) | `corps_photos.py`, `corps_worker.py`, `corps_construit.py`, `tools/head_body/neck_join.py` | Maillage LOD1 (18 439 sommets), corps **au repos**, textures et matière de peau | Réel |
| Vers MetaHuman | Mono+ | `export_metahuman.py`, `metahuman_template_handoff.py`, `observed_uv_bake.py`, `multiview_uv.py` | GLB pour *From Custom Mesh*, UV observées, masques de couverture | Cuisson réelle ; ajustement UE non qualifié |
| Textures d’un maillage à l’autre | Sans photo | `tools/head_body/texture_transfer.py` | Couleur, rugosité, normales (OpenGL ou DirectX) | Synthétique |
| Morphs Daz sur un autre maillage | Sans photo | `tools/head_body/daz_morph.py` | OBJ (topologie et UV cibles) | Synthétique |
| Human Asset Baker | Photo ou vidéo | `tools/sapiens_physics_baker` | `.sapp` (apparence, albedo Sapiens2 ou Marigold), `.sphys` (physique) | Pas de mesure réelle consignée |

### Génération, correction et agrandissement

| Méthode | Entrée | Scripts principaux | Sorties | Exécution |
|---|---|---|---|---|
| Réoptimisation d’un splat sur orbite réparée | Mono + images générées | `orbit_refine.py` (`rendu`, `optimiser`) | PLY optimisé, rapport | Synthétique |
| Orbite H3 ControlNet, ±15–90° ou 360° | Mono, photo finale facultative | `orbit_run.py`, `orbit_mesh.py`, `comfy/orbit_h3_union2.json` | Images, MP4, scène COLMAP avec provenance | **Jamais sur GPU** |
| ArtiFixer | Scène COLMAP | `artifixer_run.py`, `colmap_export.py` | Vues corrigées (puis 3DGRUT) | **Jamais** (scène relue par son code) |
| Agrandissement Lanczos / DAT / HAT / Kandinsky | Mono | worker externe, `workers/dat_worker.py`, `kandinsky_worker.py` | Couche dérivée, jamais une observation | Réel (8 recadrages) |

### Visualisation et physique

| Méthode | Scripts | Sorties | Exécution |
|---|---|---|---|
| Viewer UE5 (`projects/Splatviewer_UE`) | `tools/unreal/*.ps1`, `viewer_bridge.py` | Affichage PLY, bureau ou VR | Portes de qualification du viewer non passées |
| Physique sur splats | `tools/unreal/physics`, `AnatomyFleshRig`, `SplatDeformationLab` | Liaisons GS–maillage, essais Chaos Flesh et Newton | CPU et essais de laboratoire |

## 2. Limites de résolution et de taille

| Élément | Limite ou défaut |
|---|---|
| Préparation Sharp2 (menu) | 4 MP par défaut, 0 = natif |
| Analyse sémantique | 128 à 2048 px |
| Affinage HD | 1 MP par défaut ; 1–200 pas (`refine_direct`), 1–100 (`refine_surface`) |
| Topologie | 4096 ajouts au plus par passe |
| Échange de textures vers UE | 2 000 000 GS, 32 MP, côté 16 384 px, 512 Mio |
| Depth Pro 2 dans l’atelier | photo réduite à 1536 px de grand côté |
| Normales Sapiens2 (pilote 9E) | 768 × 1024 natif ; export 1049 × 1748 sans détail ajouté |
| FlexAvatar | 512 px ; détail des photos projeté jusqu’à 2048 px |
| Textures de l’atelier | tête 1024 par défaut, GNM 2048, mélange de calques 4096 au plus, corps 4096 (grain de peau 8192) |
| Report de textures | 2048 par défaut ; en 4096, environ 2 min 30 et 8 Go de RAM (48 000 faces) |
| Sapiens2 5B (atelier) | jusqu’à 16 Go de VRAM, une tête de sortie à la fois |
| Orbite, rendu depuis un splat | ±45° au plus ; largeur 960 par défaut en ligne de commande |
| Orbite H3 | largeur 576 (64–2048 côté maillage) ; 17n+5 images (39 jusqu’à ±45°, 73 au-delà) ; CrossView ±90° au plus |
| Réoptimisation | photo plafonnée à 2048 px (`--photo-max`) |
| Kandinsky vidéo | 361 images au plus, environ 17,5 Go de fichiers |
| ComfyUI attente | 4 h par défaut (`--delai`) |

## 3. Mesures consignées

Elles classent des variantes sur quelques cas. Aucune n’est une précision métrique.

### Splats de tête ([9F_HEAD_SPLATS](9F_HEAD_SPLATS.md))

PSNR peau depuis la photo principale ; erreur de repères sur les autres photos, en % de la distance inter-iris (plus bas = mieux).

| Sujet | Couche | Splats | PSNR peau | Trous | Erreur (sauf bouche) |
|---|---|---|---|---|---|
| A | hybride, peau Sapiens2 | 457 k | 33,09 | 0,3 % | 5,9 |
| A | hybride, peau maillage | 961 k | 33,13 | 0,3 % | 5,5 |
| B | hybride, peau Sapiens2 | 332 k | 34,3 | 1,6 % | 6,2 |
| B | hybride, peau maillage | 909 k | 32,8 | 1,8 % | 3,9 |
| C | Sapiens2 seul | — | — | — | 14,5 |
| C | SHARP seul | — | — | — | 9,9 |
| C | hybride, peau maillage | 869 k | 34,3 | 1,1 % | 8,1 |

### Forme de tête ([9F_HEAD_EYES](9F_HEAD_EYES.md))

Relief Sapiens2, écart moyen en mm sur une photo cachée :

| Sujet | 0 % | 50 % | 100 % |
|---|---|---|---|
| 1 | 0,85 | 0,66 | 0,67 |
| 2 | 0,85 | 0,59 | 0,59 |
| 3 | 0,91 | 0,78 | 0,84 |
| 4 | 0,85 | 0,79 | 0,92 |

Autres repères : contours sur la vue de face du sujet 1 (yeux 0,4 mm, lèvres 0,6, sourcils 0,6–1,1, visage 1,4) ; report GNM sur maillages d’essai 1,6 → 1,3 mm avec `--ajuster`. Reconnaissance d’une photo à l’autre (17 photos) : normales Sapiens2 5B 12/17, contre 8/17 en 1B ; la pointmap 5B n’est pas meilleure.

### Géométrie native 9E ([9E_CLOSURE](9E_CLOSURE.md), un pilote)

| Mesure (médiane) | Sapiens natif | Sapiens robuste | DP2 natif | DP2 robuste |
|---|---|---|---|---|
| GS | 1 000 382 | 9,47 % modifiés | 1 105 163 | 5,84 % modifiés |
| Angle voisin X / Y (°) | 4,090 / 4,002 | 3,650 / 3,571 | 4,333 / 4,367 | 4,311 / 4,336 |

Caméra : la translation seule échoue (19,4 px médian, 79,9 px au 95ᵉ centile) ; focale et point principal ajustés donnent 4,8 / 11,3 px.

### Cuisson UV sur gabarit MetaHuman ([9G_METAHUMAN_UV](9G_METAHUMAN_UV.md))

Une photo observe **9,3 à 32,1 %** des texels (7 photos) : tête et buste très proches 9 %, corps entier assis 32 %. Le reste est `unknown`.

### Agrandissement ×4 ([SHARP2_REGIONAL_SR](research/SHARP2_REGIONAL_SR.md))

PSNR (dB) / SSIM, 6 recadrages de visage d’une seule photo :

| Lanczos | bicubique | Nomos8kHAT | FFHQDAT | FaceUpDAT | FaceUpSharpDAT | Kandinsky c0 |
|---|---|---|---|---|---|---|
| 32,56 / 0,718 | 32,54 / 0,718 | 31,89 / 0,708 | 31,53 / 0,701 | 31,32 / 0,693 | 29,59 / 0,615 | 28,82 / 0,625 |

Aucun modèle ne dépasse Lanczos en PSNR. Sur 26 cas, FFHQDAT et FaceUpDAT gagnent en LPIPS 25 fois ([method-status](../generation/sharp2/method-status.json)). Kandinsky invente cils, taches et mèches ; le niveau 4 reste le défaut choisi par l’utilisateur.

## 4. Tests automatisés (CPU, 24 décembre 2026)

| Suite | Réussis | Ignorés |
|---|---|---|
| `generation/sharp2` | 1280 | 35 |
| `tools/unreal/physics` | 270 | 0 |
| `tools/head_eyes` | 56 | 0 |
| `tools/atelier_3d` | 33 | 0 |
| `tools/sapiens_physics_baker` | 29 | 0 |
| `tools/head_body` | 22 | 0 |
| `tests` (racine) | 8 | 0 |
| `tools/splats_multivues` | 4 | 0 |

Menu Tk sur écran virtuel : 7 réussis. Dernière campagne Windows avec RTX 4090 consignée (15 décembre) : 1160 réussis, 5 ignorés, antérieure à tout ce qui concerne l’orbite. Un test réussi vérifie le code, pas la fidélité d’un résultat.

## 5. Correctifs et patchs

### Sur du code tiers

| Cible | Fichier | Objet |
|---|---|---|
| Pixel3DMM | `tools/atelier_3d/correctifs/pixel3dmm_focale_imposee.patch` | focale imposée par l’atelier |
| Renderer UE Guwinston (révision épinglée) | `tools/unreal/physics/patch_guwinston_async.py` | chargement asynchrone |
| idem | `patch_guwinston_gpu_cache.py` | cache statique GPU |
| idem | `patch_guwinston_mapping.py` | liaisons GS–maillage |
| idem | `patch_guwinston_radix.py` | tri |

Appliqués par `tools/unreal/PrepareRenderer.ps1` sur une copie de laboratoire ; `verify_guwinston_patchset.py` contrôle les transformations en CI, sans compiler UE.

### Principaux correctifs internes consignés

| Sujet | Correction |
|---|---|
| Splats de tête : « vers », « dents », rideaux | peau échantillonnée sur le maillage recalé |
| Paupières, coins d’œil, cils, blanc projeté sur la peau | `tools/head_eyes`, cuisson séparée du globe |
| Bouche projetée sur la peau | garde de bouche dans la cuisson UV |
| Raccords de photos, couches d’yeux en miroir, halo sombre | `photo_blend.py` |
| Atelier et visionneuse ouverts aux requêtes extérieures | refus des requêtes d’une autre origine |
| Import Windows | lecture des octets exacts des blobs Git |
| Orbite | chaque image gardée à sa résolution ; chemins de modèles Windows ; Kandinsky complété à 1+8k images ; coupure de la passe 2 en turbo |

### Connus et non corrigés

- gsplat 1.6.0 ne compile pas sous CUDA 12.8 / MSVC 14.44 : rester en 1.5.3.
- ComfyUI `BlockSparseAttention` peut effacer le ControlNet s’il est placé après lui (signalé par un tiers, non vérifié ici ; non utilisé).

## 6. Réserves par famille

| Famille | Réserves |
|---|---|
| Splats d’une photo | bons de face, se dégradent en tournant ; aucun dos ; échelle apprise, non mesurée |
| Caméra | focales des différents moteurs incompatibles : pas de fusion de géométrie entre sources |
| Atelier | tailles relatives ; corps au repos, sans la pose de la photo ; réglages ajustés sur les mêmes sujets que les mesures |
| Textures | éclairage des photos partiellement présent ; zones non vues inférées ou génériques ; pas de conversion de teint au transfert |
| Génération (H3, ArtiFixer, Kandinsky) | contenu **inventé** ; ArtiFixer prend les images générées pour vraies ; ni cheveux ni vêtements dans le guide maillage |
| Multi-vues | sujet parfaitement immobile ; repère et échelle arbitraires |
| Licences | à relire avant tout usage hors laboratoire |

## Profondeur du visage mesurée sur d'autres photos (`tete/relief_photos.py`)

Un moteur à une photo devine le relief ; Sapiens2 le sous-estime souvent, déjà dans sa sortie brute. La focale n'y change presque rien (avancée du nez de 27 à 28 % entre 50 et 100 mm sur le Sujet le plus plat, contre 44 % sur ses autres photos).

- Chaque repère du visage garde son rayon dans la photo de base, seule sa distance est cherchée, avec la pose de la tête sur chaque photo ajoutée. La vue de la photo de base ne change pas.
- Au-delà de 45°, le bord du front, du nez, des lèvres et du menton est lu sur la photo découpée. Un bord caché par des cheveux, une main ou un habit ne compte pas.
- Le bord n'est la ligne du milieu que de vrai profil. À 60° environ, celui du front peut être à 3 cm du milieu (l'arcade) et celui du bas du visage est l'autre joue ; seul le nez reste au milieu. Le bord lu est donc comparé au point du visage qui dépasse le plus à cette hauteur, pas à une ligne fixe. L'essentiel de la mesure vient des repères ; le bord ne fait que l'affiner.
- Les 468 repères du visage servent : yeux, sourcils, nez, lèvres, joues, mâchoire. Par rapport à la première version (120 repères), l'écart moyen sur photo cachée baisse chez quatre sujets sur cinq et monte chez un.
- Une bouche plus ouverte sur l'autre photo fait peser moins les lèvres, le menton et la mâchoire. Le sourire a été essayé de la même façon : aucun gain, non gardé.
- Pas d'oreilles : le détecteur n'en a pas, et une même oreille est rarement visible sur deux photos. Les cheveux ne servent jamais.
- La correction est la même à gauche et à droite autant que possible ; le visage, lui, garde ses asymétries.
- Une photo seule doit être tournée d'au moins 25° ; à plusieurs, l'une d'elles d'au moins 15°.
- Avec plusieurs photos, chacune est cachée à son tour : si la forme lue sur les autres tombe moins bien sur elles, le fix se refuse.
- C'est une estimation : `metric_validated` reste faux. Une photo tournée de moins de 30° environ laisse une réponse incertaine.

Contrôle indépendant (DenseMarks, points de peau appariés entre photos, sans les repères MediaPipe), écart moyen sur photo cachée en % de la hauteur du visage, sortie brute puis fix : Sujets 1 à 5, sans ordre : 2,10 → 1,85 ; 2,18 → 2,04 ; 1,50 → 1,41 ; 1,42 → 1,38 ; 1,72 → 1,70. La note ArcFace ne monte pas (0 à −0,02). Une correction gardée ou refusée zone par zone d'après les photos cachées a été essayée : aucun gain, non gardée.
