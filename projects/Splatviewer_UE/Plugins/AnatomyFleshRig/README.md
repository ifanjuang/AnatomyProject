# Template Chaos Flesh pour UE 5.9

`AnatomyFleshRigActor` regroupe le volume Flesh, son solveur dynamique, le maillage qui pilote les os et une sonde de contact. Le template fonctionne dans une carte du viewer. Son activation est indépendante du chargement des PLY, de MetaHuman et de ML Deformer.

## Préparation

Dans le projet source, activer **Anatomy Flesh Rig** dans Plugins. Pour une copie du viewer préparée avec le moteur de rendu Guwinston, utiliser l’option dédiée depuis la racine du dépôt.

```powershell
& ./tools/unreal/PrepareRenderer.ps1 -Candidate guwinston -LabRoot 'Q:/GS_FleshLab' -WithFleshInteraction
```

Ouvrir le `Splatviewer.uproject` préparé avec une installation C++ complète de UE5.9. Dans une carte de contrôle, placer un **Anatomy Flesh Rig Actor** et renseigner le **Rest Collection** du composant **Tissue**. Le solveur appartient à l’acteur. Laisser **Primary Solver Component** vide dans Tissue pour que l’acteur l’enregistre au démarrage.

## Pose et animation

| Mode | Réglage dans l’acteur |
|---|---|
| Volume déjà posé, sans os | Utiliser un Flesh Asset préparé avec des points fixes. Laisser **Pose Driver** sans maillage et **Pose Clip** vide. Le volume symétrique du pilote sert de premier cas. |
| Pose du squelette figée | Affecter le maillage à **Pose Driver** et un clip à **Pose Clip**. Placer **Pose Start Seconds** sur la pose voulue et laisser **Play Pose Clip** désactivé. |
| Animation squelettique | Cocher **Play Pose Clip** avec le même montage. Utiliser une `AnimSequence` importée dans le projet, avec un premier clip sur place. Si le clip vient d’un autre rig, le retargeter avant de l’affecter. |

Dans les deux modes avec os, le Flesh Asset doit contenir les liaisons os-tissus du maillage pilote. Préparer le volume et ses attaches dans la même pose et le même repère. L’acteur vérifie le squelette du clip et la compatibilité des liaisons. En cas d’incompatibilité, il consigne l’erreur et laisse le solveur sans volume. Les cibles des tissus suivent la pose squelettique lue avant la simulation. Les os sont cinématiques et les tissus libres répondent à la gravité et aux contacts.

### Source MetaHuman

Réutiliser le **Skeletal Mesh du corps** du MetaHuman pour **Pose Driver**, puis affecter une animation du corps retargetée sur son squelette. Préparer le Flesh Asset avec ce même maillage dans Dataflow et enregistrer les attaches après tétraédrisation. Un volume fixé par indices du pilote synthétique permet de vérifier le contact en pose fixe. Pour l’animer, il faut lui ajouter des liaisons os-tissus.

Le visage MetaHuman, son animation et la peau visible se raccordent ensuite à la sortie du solveur. Pour un maillage visible, préparer les liaisons de surface vers le volume. Pour un GS, utiliser le pont tétraédrique avec une correspondance vérifiée entre les splats et le volume. [Pont tétraédrique du dépôt](../../../../tools/unreal/physics/tet_bridge.py) · [Audit du montage Emil](../../../../tools/unreal/physics/FleshAnatomyPilot.md#montage-emil-depic-et-application-au-pilote)

## Contact interactif

Dans **Contact Probe**, choisir un Static Mesh qui possède une collision simple de type sphère, boîte ou convexe. Placer la sonde hors des tissus dans la pose de départ. Le template inscrit cette forme dans le gestionnaire de collisions Flesh du même solveur. Dans le Blueprint de la carte, passer la position monde du curseur ou du contrôleur à **Move Contact Probe** pour déplacer la sonde. Déplacer la sonde progressivement, puis retirer l’appui. Le transfert physique agit de la sonde vers le tissu.

Commencer avec trois observations dans la même carte. En pose fixe, vérifier que les attaches restent en place à l’approche et au retrait de la sonde. En animation seule, vérifier que les points d’attache suivent les os. Avec le clip et la sonde actifs, vérifier que le tissu se déforme localement tout en continuant à suivre le clip. Une seconde passe peut mesurer le volume, la pénétration, le temps de retour et les inversions de tétraèdres. La compilation et ces essais natifs restent à effectuer sous UE5.9.
