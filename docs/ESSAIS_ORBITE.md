# Orbite 360 : essais, réglages lus et incidents

Complète [REPRISE.md](REPRISE.md). Sujets désignés par des lettres ; photos, noms et sorties restent hors du dépôt. Une graine par essai sauf mention : les petits écarts ne prouvent rien.
Identité : ressemblance ArcFace (1 = identique). Forme : écart moyen des repères (plus bas = mieux). dB : fidélité aux images jamais apprises.

## Références données à ORB360 (800 px × 124, fond gris, turbo 4 étapes)
Sujet A, jugé sur une photo cachée à 47°. Forme en % de la distance entre les yeux.

| Références | Identité | Forme |
|---|---|---|
| une photo de face | 0,65 | 2,59 |
| face + dos par contour inversé | 0,65 | 2,75 |
| face + vrai profil | 0,70 | 2,49 |
| face + dos inversé + vrai profil | 0,73 | 2,30 |
| face + 3 rendus d'un autre moteur | 0,63 | 2,97 |
| face + ControlNet de profondeur 0,8 | 0,66 | 2,81 |

Sujet B, jugé sur un profil caché à 65°. Forme en % de la hauteur du visage. Repère : de vraies photos contre ce profil donnent 0,45 à 0,57.

| Références | Identité | Forme |
|---|---|---|
| une photo de face | 0,33 | 3,53 |
| face + trois-quarts | 0,27 | 3,46 |
| face + trois-quarts, teinte de peau accordée | 0,35 | 3,19 |
| idem + dos inversé | 0,34 | 3,96 |
| idem, références dans l'ordre du tour | 0,37 | 3,70 |

Ces notes image par image ne suffisent pas : voir la cohérence 3D.

## Cohérence 3D (sujet A, 15 images jamais apprises)

| Tour | InfiniSplat seul | Affiné sur le tour |
|---|---|---|
| face seule | 24,44 | 28,10 |
| face + dos | 22,71 | 27,04 |
| face + profil (autre coiffure) | 21,58 | 26,46 |
| face + dos + profil | 19,61 | 24,25 |

## Affinage gsplat sur le tour (3000 pas)

| Sujet | InfiniSplat seul | Affiné | Temps ajouté |
|---|---|---|---|
| A | 23,2 dB | 26,5 dB | 1 min |
| B | 21,1 dB | 24,9 dB | 2 min 30 |

## Réglages lus dans les notices (pas tous essayés)
- **ORB360** ([carte](https://huggingface.co/OxBee/MiniMax-H3-ORB360-CardSpin)) : entraîné en 800 × 800 × 124, 1024 × 73 et 1600 × 22, fond gris uni, 1 à 4 photos avec leur angle.
- **CrossView Warp** ([LoRA](https://huggingface.co/Cseti/MiniMax-H3_Ref2VA-LoRA-CrossView-Warp_v1), [nœud](https://github.com/cseti007/ComfyUI-CrossViewWarp)) : consigne = le seul mot `crossview` ; force 0,8 à 1 ; nombre d'images 17k+5 ; magenta (255, 0, 255) là où rien ne se projette. Angles publiés pour la version LTX seulement : sûrs +30/−20°, couverts +45/−35°.
- **Turbo Fusion** ([carte](https://huggingface.co/lightx2v/Minimax-H3-Turbo-Fusion)) : Ref2VA, 4 ou 8 étapes, Euler, décalage 12/3, sans autre turbo empilé. Version ComfyUI légère : 808 Mo.
- **TaoMate-RefVSR** (via [crisalida-studio](https://github.com/Arturogpj/crisalida-studio)) : en plus de MiniMax H3, environ 1,9 Go ; 2 étapes, force 2,0, repeint 0,65, 6 photos au plus ; recherche et démonstration seulement ; adresse des poids à trouver.
- **Pores de vrais scans** (même dépôt, `refine/skin.py`, code MIT) : cartes 4096 issues de [HSRD-100](https://huggingface.co/datasets/digitalrealitylab/HSRD-100) (CC BY 4.0) ; relief passe-haut en lumière linéaire, luminance seule, lèvres et barbe exclues.
- **Écorché** ([dépôt](https://github.com/Charleeh/ecorche)) : homme adulte, 634 maillages, CC BY-SA 4.0, sans squelette animé, physique ni outil d'ajustement.

## Incident
2026-12-30 : la carte graphique a disparu du système (« GPU is lost ») pendant un rendu léger, un seul calcul en cours. Le journal Windows montrait des erreurs du pilote NVIDIA plusieurs heures avant (version 621.47). Redémarrage nécessaire. Cause inconnue : enregistrer température et consommation pendant les longs essais (`nvidia-smi --query-gpu=timestamp,temperature.gpu,power.draw,memory.used --format=csv -l 10`).

## Tours à ±30° refaits avec `tours_hauteur.py` (sujet A, 2026-12-31)
Graine 4, CrossView 640 px, 8 étapes, force 0,8. Affinage 6000 pas depuis les splats du tour à 0° (déjà affinés 3000 pas). Guides : 13 % et 30 % de la personne en magenta, comme à l'essai d'origine.

| Splats | dB 0° | dB +30° | dB −30° | Identité (photo cachée 47°) | Forme |
|---|---|---|---|---|---|
| tour à 0°, 3000 pas | 28,10 | 21,70 | 22,95 | 0,624 | 3,27 |
| témoin : tour à 0°, 6000 pas de plus | 29,11 | — | — | 0,653 | 3,48 |
| trois hauteurs, consigne `crossview` | 28,05 | 27,75 | 30,51 | 0,697 | 3,24 |
| trois hauteurs, phrase longue | 28,02 | 27,89 | 30,72 | 0,688 | 3,25 |

La durée seule donne +0,03 d'identité, les hauteurs +0,07. Le témoin garde un trou sous le menton et un pull taché vu d'en bas. Les deux consignes se valent : `crossview` est gardée. Carte : 82 °C et 427 W au plus.

## Cinq hauteurs, ±30° et ±45° (sujet A, 2026-12-31)

| Splats | Identité (photo cachée 47°) | Forme |
|---|---|---|
| trois hauteurs | 0,697 | 3,24 |
| cinq hauteurs, ±45° repartis des tours à ±30° | 0,650 | 3,08 |
| cinq hauteurs, ±45° repartis du tour à 0° | 0,656 | 2,98 |

Forme un peu meilleure, visage moins ressemblant : trois hauteurs restent le réglage retenu.

## Vraie photo de face reportée sur le visage (sujet A, 2026-12-31)
Splats du visage divisés en quatre, forme ensuite inchangée.

| Réglage | Détail bien placé à 0° | Identité | Forme | De côté |
|---|---|---|---|---|
| sans report | 0,63 | 0,697 | 3,24 | peau lisse |
| forme et couleur réglées sur la seule face | 0,99 | 0,660 | 3,01 | mouchetures |
| couleur seule, partie du détail de la photo | 0,86 | 0,695 | 2,83 | presque propre |

Le second réglage est retenu pour la suite. Essai sur un seul sujet, script pas encore dans le dépôt. L'agrandissement latent H3 reste à essayer pour les côtés.

## Splats vers mesh MHR texturé (sujet A, 2026-12-31)
Conversion existante (`topologie.py`, réglages par défaut) depuis les splats avec photo reportée : texture de 4608 px tirée de la seule photo de face (les couleurs ne viennent pas des splats), grain et taches conservés, environ 3 minutes. Rendu comparé sans cheveux ni globes des yeux. Les splats restent plus ressemblants.
Piste pour le détail fin dans les splats : une texture par splat (Textured Gaussians et dérivés, voir [DEPOTS_PAR_TYPE.md](research/DEPOTS_PAR_TYPE.md)), pas encore installée.

## Textured Gaussians : compilation refusée sous Windows (2026-12-31)
[Dépôt](https://github.com/bchao1/textured_gaussians) (réimplémentation indépendante, Apache-2.0, fork de gsplat 1.4.0, testé par ses auteurs sous Linux). Cloné hors du dépôt, compilation à la volée avec torch 2.7.1 et CUDA 12.8 : `cudafe++` s'arrête sur une violation d'accès (0xC0000005), y compris après avoir remplacé `torch/extension.h` puis réduit les en-têtes à ATen dans les fichiers `.cu`. Rien n'a été exécuté.
Pistes non essayées : autre version de CUDA, Linux ou WSL2, ou reporter seulement son noyau de rastérisation texturée dans la version de gsplat déjà compilée.

## Second sujet : trois hauteurs et report de photo (2026-12-31)
Chaîne complète refaite sur un sujet B, une photo de face, profil réel à 65° tenu à l'écart.

| Profil caché | Identité | Forme (plus bas = mieux) |
|---|---|---|
| Témoin 0° seul, 3000 + 6000 pas | 0,322 | 3,97 |
| Trois hauteurs (0°, ±30°) | 0,298 | 4,11 |
| Trois hauteurs + photo reportée | 0,287 | 4,11 |

- **Trois hauteurs** : à l'œil, gain net en vue plongeante et surtout en contre-plongée, où le témoin se disloque ; aucune différence visible à hauteur des yeux. Les notes sur le profil sont un peu moins bonnes, à l'inverse du sujet A. Pas de conclusion sur les notes : un troisième sujet est nécessaire.
- **Report de la photo** : détail bien placé 0,51 → 0,55 seulement, mouchetures sur les côtés et les sourcils. Non retenu en l'état.

## Difix sur les rendus (2026-12-31)
[Difix3D](https://github.com/nv-tlabs/Difix3D), modèle `nvidia/difix_ref` (5,2 Go, recherche et non commercial), installé hors dépôt avec `diffusers` 0.25.1. Un pas, t = 199, 1024×576, photo de face recalée en référence, environ 1 s par image.

Sujet B, à l'œil : les rendus abîmés en vue plongeante et en contre-plongée du témoin sont réparés, les yeux flous des vues de côté redeviennent nets. Correction en 2D seulement : les splats ne sont pas encore réentraînés, et la cohérence d'une vue à l'autre n'est pas mesurée.

### Splats réentraînés sur les vues corrigées (sujet B)
45 vues (5 hauteurs × 9 angles) corrigées par Difix puis ajoutées à l'entraînement, 3000 pas. Témoin : même durée sans ces vues.

| Profil caché | Identité | Forme (plus bas = mieux) |
|---|---|---|
| Tour simple, témoin | 0,311 | 3,84 |
| Tour simple + Difix | 0,336 | 4,04 |
| Trois hauteurs, témoin | 0,313 | 4,11 |
| Trois hauteurs + Difix | 0,340 | 4,33 |

Sur des vues non apprises : Difix réduit nettement les défauts de haut et de bas du tour simple sans les supprimer ; les trois hauteurs restent plus propres que « tour simple + Difix ». Identité un peu meilleure, forme un peu moins bonne. Un seul sujet.

## Troisième sujet (sujet C, 2026-12-31)
Même chaîne que le sujet B : photo de face seule, tour simple contre trois hauteurs, puis réentraînement avec les vues corrigées par Difix.

**Réglage de Difix** (pas de diffusion t, quatre vues) : à 99 les vues abîmées le restent ; 199 (valeur d'origine) les répare ; à 399 la peau se lisse et des défauts reviennent. t = 199 gardé. Nombre de vues et de pas jamais balayés.

**À l'œil** (vues non apprises pour la comparaison Difix) :
- trois hauteurs : gain très net en vue plongeante et en contre-plongée ; rien de visible à hauteur des yeux ;
- Difix sur le tour simple : répare en grande partie les yeux et le bas du visage ;
- Difix après les trois hauteurs : petit gain sur les yeux en vue de côté ;
- l'arrière de la tête reste flou dans les quatre cas.

**Notes** : aucun profil caché mesurable pour ce sujet (tête trop petite sur la seule photo de profil). Le 3/4 caché disponible n'est tourné que d'environ 12° : identité 0,695 à 0,717 et forme 0,81 à 0,86 pour les six nuages, écarts trop faibles pour conclure.

**Bilan sur les sujets** : les trois hauteurs gagnent à l'œil sur trois sujets ; les notes sur profil ne tranchent pas (mieux sur A, un peu moins bien sur B). Difix en 3D : deux sujets (B, C).

### Réglages du moteur Orbite 360
Les deux méthodes sont deux cases décochées du moteur, indépendantes : « hauteurs » (`tours_hauteur.py`, `--remplace`) puis « difix » (`repare_vues.py` rendre, `difix_vues.py`, `repare_vues.py` entraine). Les nuages d'avant sont gardés (`gaussians_un_tour.ply`, `gaussians_sans_difix.ply`). Étapes d'entraînement et de Difix rejouées sur le sujet C ; le moteur complet, lancé depuis l'interface, n'a pas encore été essayé. L'entraînement à trois hauteurs a pris 40 min au rejeu contre 7 min la première fois, cause non établie.
