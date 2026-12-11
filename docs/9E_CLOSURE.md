# 9E — Bilan de clôture et portes restantes (11 décembre 2026)

**État : socle de développement multi-source opérationnel, qualification complète ouverte.** Ne pas confondre clôture du développement natif expérimental, validation métrique/anatomique et capacité de développer 9F en mode diagnostic. Aucune nouvelle publication qualifiée. Flags metric_validated=false, independent_view_validated=false, geometry_published=false, F_ready=false restent inchangés.

## Acquis et éléments traçables

- Base Windows historique : 1007 réussis / 5 ignorés, avant les correctifs ultérieurs ; ne pas présenter comme suite actuelle.
- PR #6 : hypothèses de caméra et recalage rigide à XYZ fixes, tests synthétiques ; pas de calibration physique démontrée.
- PR #7 : précision explicite des normales, contrôles et mémoire ; 5B FP32 offload des normales non implémenté.
- PR #8 : export direct SAPIENS XYZ FP32 / DP2 Z+K depuis contextes scellés sans PLY SHARP. Sur un pilote réel : 1 000 382 et 1 105 163 GS, intersection UV de 983 646. Les supports appariés ne sont pas un recalage 3D.
- PR #9 : comparaison des quatre PLY en ortho et mesures de covariance, rugosité et support. Essai réel réussi sur ce pilote ; SAPIENS visuellement plus régulier, DP2 parfois plus détaillé mais bruit possible. Ni exactitude ni classement universel établis. La translation d'affichage échoue au gate (médiane 19,43 px, P95 79,89 px). B2 non conservatif ; pas de fusion directe.
- PR #10 : normales robustes multiscale facultatives, centres, valeurs propres des covariances, RGB, opacité et support préservés. Merge 4a66438a4b9d0d084e61c7da098c58ea0554ffd9 ; [CI CPU réussie](https://github.com/ifanjuang/AnatomyProject/actions/runs/48844341453). Le rendu réel des candidats robustes n'a pas encore été vérifié.
- Transport mono/multifaces synthétique historiquement validé, pas de liaison anatomique réelle qualifiée. Les données personnelles restent hors Git.

## Dernière campagne pour figer le socle natif 9E

1. **Non-régression de la représentation** : relancer le comparateur PR #10 sur les PLY déjà calculés, avec --refine-normals --render et le même rapport d'alignement scellé, dans un nouveau dossier. Comparer N0/N1 RGB, gris, alpha et silhouettes, nombre de lignes, résidus, distribution des changements et radii. Vérifier préservation exacte des champs non rotationnels. Rejeter les orientations si dégradation ; conserver N0 si le gain n'est pas démontré. Pas besoin de nouvelle inférence.
2. **Caméra et précision** : exploiter les diagnostics --camera-hypotheses sur les données existantes. Compléter le contrôle de précision sur les autres pilotes seulement si requis pour trancher la politique de précision. Aucun classement global sur un cas. Chaque source incompatible reste native, non fusionnée. L'identifiabilité de K et l'échelle physique exigent preuves indépendantes. Ne pas forcer de B2 ou ARAP pour passer un gate.
3. **Suite de régression Windows** : exécuter la suite CPU complète du moteur importé avec le worker legacy existant, sans upgrade. Archiver résumé, commit, version et skips motivés ; ne pas extrapoler CI ciblée ou résultats historiques. Vérifier également l'absence de changement du chemin SHARP stable.
4. **Bilan de qualification** : documenter résultats de la campagne, candidats retenus et rejets ; conserver une référence native immuable. Si ces contrôles passent, figer une pré-release 9E de développement natif, explicitement non qualifiée anatomiquement. Pas de modification du tag v0.1.0-9e.1.

## Portes qui restent ouvertes même après le gel expérimental

- T1 : matrice 1B/5B BF16/FP16/FP32 contrôlée incomplète. Aucun besoin de faire passer toutes les combinaisons si elles sont explicitement rejetées/non supportées.
- T2 : axes, focale et échelle physique, recalage inter-source réel non démontré. Bloque fusion de géométrie, pas RGB/normal HD sur candidat natif indépendant.
- T3 : normales directes 1B FP32 / 5B BF16, repère et signe, comparaison aux normales géométriques. À qualifier avant usage Ndetail ou fusion ; 5B FP32 à développer seulement si nécessaire.
- T4 : fusion géométrique multifréquence, corrections ARAP/transport si justifiées. Reste opt-in et bloquée sans repère commun fiable ; ne pas conditionner l'analyse HD monoculaire à une fusion qui n'apporte pas de gain.
- T5 : mapping sémantique vérifié, ressources et runtimes RDF/Pixel3DMM/MHR/SAM3D, bindings anatomiques réels et quatre modes mono/multifaces, validation indépendante et non-régression. Portes obligatoires avant promotion canonique/atlas anatomique et fusion multiphoto. Ne pas les supprimer ou les déclarer réussies en déplaçant leur implémentation vers 9G.

**Décision de séquencement** : 9F peut avancer expérimentalement sur UV0 et géométries natives scellées sans attendre la résolution de tous les problèmes de caméra ou de binding ; les features exigeant le repère commun restent bloquées. Priorité 9F : RGB original HD, normales directes et Ndetail distinctes, inférences locales avec transformations explicites, analyse de résolution, empreintes et densité utile, stockage d'observations versionnées. 9G anatomie canonique, 9H atlas UV0/UV1/UV2 construit et testé avant 9I fusion multiphoto. Fusion de géométrie en 3D canonique, observations surfaciques indexées par atlas, atlas dérivé itératif. Voir [roadmap](../ROADMAP.md) et [plan de convergence](research/SHARP2_INTEGRATION_PLAN.md).

## Exécution locale

Utiliser le comparateur déjà exécuté avec le même --native-report et --alignment-report, ajouter --refine-normals et choisir une nouvelle sortie. Voir [normal refinement](9E_NATIVE_NORMAL_REFINEMENT.md). Pour la suite CPU, depuis generation/sharp2, utiliser le Python du worker legacy existant : python -m pytest -q (avec son chemin explicite sous Windows). Aucun environnement, poids ou résultat réel n'est ajouté par ce document. Aucun nouveau test local/GPU n'a été exécuté lors de cette révision. La compilation UE native reste une qualification séparée.
