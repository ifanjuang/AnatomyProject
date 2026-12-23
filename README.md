# AnatomyProject

Laboratoire interne de recherche : génération, préparation anatomique et rendu interactif de Gaussian Splats.

**État : expérimental.** Le socle 9E est consolidé, sa qualification reste ouverte. Des diagnostics 9F et un atelier local de tête et corps 3D existent ; aucun n'est qualifié (`F_ready=false`). La qualification GPU, la compilation UE native et la validation anatomique sont distinctes de l'intégration du code.

## Où trouver quoi

| Composant | Rôle |
|---|---|
| [`generation/sharp2`](generation/sharp2/README.md) | Moteur de génération, CLI, worker et tests |
| [`tools/atelier_3d`](tools/atelier_3d/README.md) | Atelier local : des photos vers une tête et un corps 3D |
| [`tools/head_eyes`](tools/head_eyes/README.md), [`tools/head_body`](tools/head_body/README.md) | Modules génériques et testés : yeux, menton, raccord tête-corps |
| [`tools/sapiens_physics_baker`](tools/sapiens_physics_baker/README.md) | Préparation Human Asset (`.sapp`, `.sphys`) |
| `tools/unreal` | Build, packaging, physique et correctifs de renderer |
| [`projects/Splatviewer_UE`](projects/Splatviewer_UE/README.md) | Viewer Unreal |
| `tools/9e`, `tools/9f` | Scripts de qualification et d'analyse |
| `tests`, `dependencies` | Tests racine ; sources épinglées et provenance d'import |

Documentation : [index](docs/README.md) · [architecture](docs/ARCHITECTURE.md) · [roadmap](ROADMAP.md) · [changelog](CHANGELOG.md) · [règles de développement](AGENTS.md)

## Règles de dépôt

Un seul arbre de code ; les versions sont des tags et des GitHub Releases, jamais des copies de dossiers. Les environnements, checkpoints, photos, reconstructions et builds restent hors Git. Les bibliothèques et modèles tiers restent des dépendances distantes.
