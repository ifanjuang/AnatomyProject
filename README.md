# AnatomyProject

Monorepo de recherche et développement pour la génération, la préparation anatomique et le rendu interactif de Gaussian Splats.

**État : consolidation 9E expérimentale, import complet des composants à terminer.** Aucune intégration 9F. Le dépôt a été initialisé avec les scripts de qualification et la documentation ; les sources complètes sont préparées séparément pour un import contrôlé. Voir [architecture](docs/ARCHITECTURE.md), [roadmap](ROADMAP.md), [dépendances](dependencies/sources.json), [reprise 9E](docs/9E_GEOMETRY_HANDOFF.md) et [migration](docs/IMPORT.md).

La cible est un seul dépôt de code : `generation/sharp2`, `tools/sapiens_physics_baker`, `tools/unreal`, `projects/Splatviewer_UE`. Les versions seront des tags et GitHub Releases, jamais des copies de dossiers. Les environnements, checkpoints, photos, reconstructions et builds restent hors Git. Les bibliothèques et modèles tiers restent des dépendances distantes, pas des copies vendoriées. La qualification GPU, UE natif et anatomique est distincte de l'intégration du code.
