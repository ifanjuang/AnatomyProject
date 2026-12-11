# Sharp2 0.3.0-dev4 — ergonomie et suivi de génération

Base : archive 0.3.0-dev3-HD-pilot. Mise à jour par extraction à la racine de Sharp2, LichtFeld fermé. Ne pas relancer setup si `.sharp2-worker` est déjà validé. Aucune dépendance nouvelle, aucun poids inclus.

## Parcours recommandé
1. Source : choisir une image. La focale Auto provient des métadonnées si disponibles. En leur absence, SHARP Native est volontairement désactivé : générer le preview DP2 S puis cliquer **Use preview focal for all methods** afin de verrouiller la focale DP2 en pixels de la source. Relancer le preview S avant calibration si la focale change.
2. Camera & optics : sélectionner Brown-Conrady si l'image est réellement distordue et si la focale est connue. k1 est visible en mode standard ; k2/k3/p1/p2 en mode Advanced. Les valeurs restent visibles et Reset distortion restaure zéro. Le bouton **Check optical correction (CPU)** utilise le même rectificateur que le moteur, sans charger DP2 ou SHARP. Pas de rectification automatique pendant le déplacement des curseurs. Les profils produisant des pixels hors image sont toujours refusés (pas de crop ou d'intrinsèques modifiés silencieusement). Cette limite peut concerner des valeurs positives ou des profils tangentiels. Les limites de curseur sont des choix ergonomiques, pas une calibration physique universelle. Correction monoculaire seulement.
3. Metric calibration : générer S, puis Pick A et Pick B. Survol de l'image avec un point armé : loupe 2×/4×/8× et coordonnées. Le centre de la loupe correspond au curseur ; les clics s'effectuent sur l'image principale. Les croix A (ambre) et B (cyan) sont liées aux coordonnées normalisées et restent après Apply scale. Les coordonnées numériques sont accessibles en Advanced pour retouche fine. Les marques ne sont pas enregistrées dans une image ni dans la scène ; elles restent tant que le panneau et la référence caméra restent valides. Une nouvelle source ou une correction optique invalide les points. La loupe privilégie le RGB rectifié natif si le cache le contient. La profondeur S est limitée à 1 MP et le calcul final utilise la profondeur du modèle final ; la loupe n'ajoute pas d'information métrique. Calibration à deux points pour SHARP+DP2 et Direct GS, pas encore SHARP Native.
4. Reconstruction : choisir une des trois méthodes. Les options avancées restent conditionnelles. Les modules HD pilote restent accessibles via diagnose-hd.ps1, mais ne sont pas activés dans Generate All. Aucun moteur fictif affiché.
5. Sequence : visible uniquement pour vidéos/dossiers. Les splats sont encore indépendants, sans persistance 4D.
6. Clipping & export : formats existants inchangés.
7. Batch & results : traitement par lots et ouverture manuelle du résultat. **Previous result** sélectionne le PLY précédent de la session sans toucher à la scène. Cette commande n'est pas une restauration du viewport.
8. Diagnostics : console et logs. La barre de progression en haut affiche le nombre de frames terminées dans la phase active (DP2 puis reconstruction), le fichier courant et le temps écoulé. Lorsque la longueur vidéo n'est pas connue, affiche le compteur sans pourcentage. Une image unique peut passer de 0 à 100 % par phase ; aucun faux pourcentage d'inférence ni ETA. Les détails de chargement/inférence/export proviennent des logs. Les contrôles de génération sont désactivés pendant les calculs.

## Protocole de validation cible
- Exécuter validate.ps1 puis (LichtFeld fermé) validate.ps1 -SmokeImage 'Q:\Inputs\n.jpg'.
- Dans LichtFeld, sélectionner une image et vérifier que slider et valeur évoluent ensemble. Tester k1 négatif modéré avec focale connue, Reset et Check optical correction. Un profil hors image doit afficher un message, pas produire de carte trompeuse.
- Générer S, cliquer A et B, survoler à différentes positions, changer la taille du panneau, vérifier la loupe et les croix, puis Apply scale. Contrôler les références dans animation.json. Changer la focale et vérifier l'invalidation des repères.
- Lancer Generate All puis Resume ; vérifier les phases et le temps écoulé ; tester Cancel sur une séquence. Lancer avec import automatique toujours désactivé et ouvrir manuellement le PLY.
- Tester dans LichtFeld 0.5.3 puis une version récente en installation parallèle. Les nouveaux outils natifs de calibration/mesure ne sont pas invoqués dans cette livraison : leur API et la compatibilité hôte doivent d'abord être validées. Le mode d'export sécurisé est conservé ; le preview 3D existant utilise encore les opérations natives.
- Si fermeture de LichtFeld, récupérer worker_logs/host-completion.log et les événements Application 1000/1001 Windows.

## Vérifications effectuées ici
Tests CPU, contrat RML/Python avec hôte simulé, lecture/écriture de PLY et reprise sur cache synthétique. Aucun rendu RmlUI réel, GPU, PowerShell Windows ou import LichtFeld n'a été exécuté dans cet environnement. La fermeture native n'est pas diagnostiquée. Les nouveaux curseurs, l'overlay et la loupe doivent être testés dans le vrai hôte (échelle DPI, disposition, dispatch des événements, texture). Le raffinement gsplat reste expérimental ; SAM, Marigold et fusion multivue/temporelle non intégrés.

## Références de mise en œuvre UI
- RmlUi data views/controllers : https://mikke89.github.io/RmlUiDoc/pages/data_bindings/views_and_controllers.html — input range, data-value, événements, propriétés dynamiques.
- RmlUi pointer events : https://mikke89.github.io/RmlUiDoc/pages/rcss/user_interface.html — overlays qui ne capturent pas les clics.
- LichtFeld Plugin API : https://lichtfeld.io/docs/api-reference/ — panneau retained/RML et contrôle de sliders. Aucun helper spécifique à une nouvelle version n'est imposé.
