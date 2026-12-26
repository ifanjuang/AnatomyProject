# Corps entier — de la mesure à une hypothèse mécanique

**Question à trancher pour chaque région.** Le même modèle individuel, piloté par le mouvement et les contacts réellement observés, prédit-il une nouvelle prise ? Si oui, conserver ses paramètres. Si deux explications produisent les mêmes observations à la précision disponible, publier les deux et définir la mesure qui permettrait de les départager.

## Lire les chiffres avec leur contexte

Joindre [references.csv](references.csv) à [conditions.csv](conditions.csv) sur `protocol_id`. La clé d'une valeur comprend aussi `site, condition, quantity, statistic`. Les 115 lignes couvrent six protocoles chiffrés. Les autres fiches documentent les essais complémentaires des PDF. Les revues servent à l’interprétation et ne forment pas de nouvelles cohortes.

- `NR` signifie information non établie dans les passages consultés. Un vêtement non renseigné ne permet pas de conclure à une surface découverte. La colonne tenue concerne la zone étudiée.
- Lire `statistic` du registre pour l’âge, la taille et la masse (ET = écart type), celui du tableau numérique pour la grandeur. Les données de groupe sont descriptives. Ne jamais affecter une moyenne à une personne, reconstituer une masse à partir du seul IMC ou confondre masse totale et masse mobile locale.
- Les effectifs décrivent l’étude ou la sous-étude. Les trois fiches spine concernent la même participante et les deux fiches traj décrivent deux personnes d’une seule expérience. Une ligne par condition ou par axe ne constitue pas un nouveau sujet. Un `shared_estimate` identique et non vide indique une seule estimation à compter une fois.
- Avant de comparer deux nombres, vérifier la grandeur, le point de référence, l’axe, le support observé, le geste, la fenêtre, la bande de fréquence et l’unité. Garder les références non comparables comme contexte descriptif.

## Valeurs utilisables et calculs

### Bras et jambes, indentation MULTIS

Coefficients de compliance en mm²/N avec erreur type entre parenthèses. Les codes désignent les faces antérieure A et postérieure P du membre droit. Les coefficients sont issus du modèle statistique par site du [tableau 1](https://pmc.ncbi.nlm.nih.gov/articles/PMC10121013/). La vitesse de charge manuelle n’était pas contrôlée.

| Site | Muscle | Graisse |
|---|---:|---:|
| Avant-bras LA_A | 13,36 (2,02) | 26,94 (4,10) |
| Avant-bras LA_P | 8,49 (1,66) | 44,96 (8,00) |
| Bras UA_A | 17,03 (1,36) | 27,21 (5,95) |
| Bras UA_P | 18,75 (1,90) | 38,13 (4,42) |
| Jambe LL_A | 6,87 (0,61) | 12,29 (3,98) |
| Jambe LL_P | 10,49 (1,06) | 27,82 (5,39) |
| Cuisse UL_A | 18,85 (1,88) | 17,52 (4,766) |
| Cuisse UL_P | 14,67 (1,03) | 23,31 (4,39) |

Exemple fictif LA_A pour une aire de 100 mm², 10 mm de muscle et 5 mm de graisse. La pente apparente à effets fixes vaut `100 / (13,36 × 10 + 26,94 × 5) ≈ 0,373 N/mm`. Les épaisseurs doivent provenir du même site. Cette pente dépend de la sonde, de l’épaisseur et des conditions d’appui. Elle ne s’exporte pas directement comme module en Pa, amortissement ou propriété Flesh.

### Paroi abdominale, charge et activation

[Remus, tableaux 1–2 et figure 4](https://pmc.ncbi.nlm.nih.gov/articles/PMC11157078/). Dix hommes, 74,1 ± 7,67 kg, pantalon ample, sonde hémisphérique de rayon 10 mm à 5 ± 1 mm/s. Pentes moyennes approximatives en N/mm. Au repos, séparation à 45 % de la course maximale locale. En activation, pente sur la partie linéarisée après mise en tension.

| Site et position du sujet | Repos initial | Repos final | Actif |
|---|---:|---:|---:|
| R1 ligne blanche, sur le dos | 0,34 | 0,56 | 1,42 |
| R2 grand droit, niveau ombilical, sur le dos | 0,29 | 0,56 | 1,39 |
| R3 grand droit inférieur, sur le dos | 0,24 | 0,49 | 1,43 |
| R4 paroi latérale, sur le dos | 0,26 | 0,41 | 1,08 |
| R5 flanc, couché sur le côté gauche | 0,25 | 0,62 | 1,36 |
| R6 érecteurs lombaires, sur le ventre | 0,72 | 2,31 | 5,22 |

Sur un segment linéarisé, `ΔF = pente × Δenfoncement`. Intégrer chaque segment séparément pour une course franchissant le seuil. R4 et R5 diffèrent aussi par la posture. Une vitesse unique ne permet pas de retrouver la dépendance visqueuse à la vitesse.

### Fessiers, omoplate, cuisse et thorax

| Protocole | Mesure publiée | Interprétation et contrôle |
|---|---|---|
| [IRM assise](https://doi.org/10.1016/j.clinbiomech.2010.01.019), résumé | Réductions muscle / ensemble / graisse en %. Neutre 72 / 59 / 35, latéral 10° 85 / 70 / 39, latéral 20° 87 / 72 / 41, avant 20° 79 / 67 / 42, avant 40° 74 / 64 / 42 | Référence assise déchargée. Le 42 % est commun aux deux inclinaisons avant. Pour une épaisseur initiale fictive de 40 mm et une réduction de 59 %, il reste 16,4 mm. Ne pas déduire une perte de volume, une limite admissible ou un réglage pour la course. |
| [Omoplate](https://pmc.ncbi.nlm.nih.gov/articles/PMC9460682/) | Entre 4,3° et 146,1° d’élévation moyenne, migrations médianes de 30,4 mm à l’angle acromial, 53,1 à la racine de l’épine et 70 à l’angle inférieur | Dix hommes, vingt épaules. Deux poses, sans information de vitesse. Vérifier la robustesse du rig au choix du marqueur. |
| [Descente](https://pmc.ncbi.nlm.nih.gov/articles/PMC12092359/) | À −15 %, vitesse moyenne 13,0 ± 1,4 km/h, durée 39,8 ± 13,2 min. Sous compression unilatérale, magnitude vibratoire −15,1 %, fréquence médiane −11,7 % | Vingt participants, seize pour les accélérations. Fenêtre de 250 ms après impact, ondelettes 10–130 Hz. Séparer début et fin d’effort. Une vidéo à 120 images/s ne couvre pas cette bande. |
| [Chen, tableau 2](https://pmc.ncbi.nlm.nih.gov/articles/PMC11779907/) | 45 RMAE de 1,90 à 8,89 %. Course 4, 6, 8 km/h et montées de genoux 120, 140, 160/min en X et Y. Corde 100, 120, 140/min en Y seul | Trois sujets, 58–60 kg, 160–162 cm, 24–28 ans, sans soutien-gorge. Comparer les erreurs à tâche et axe identiques. Il manque la profondeur dans ce tableau. Voir les [limites de la formule](README.md#contrôles-contre-les-faux-bons-résultats). |

## Construire un essai qui distingue les causes

Une même vitesse de course peut correspondre à des longueurs de pas, temps d’appui et accélérations du bassin différents. Pour un support sinusoïdal de course crête A et fréquence f, l’accélération crête vaut `A × (2πf)²`. À 10 mm, passer de 1 à 2 Hz donne 0,395 puis 1,579 m/s². Même geste apparent, excitation quadruplée. Faire un second essai synthétique à 2 Hz et 2,5 mm pour retrouver l’accélération initiale. Conserver le signal complet et la direction, même lorsque les pics coïncident.

| Cause possible | Comparaison à organiser | Indice qui permet de trancher |
|---|---|---|
| Erreur de caméra ou du rig | Rejouer une rotation rigide et retirer successivement chaque repère d’appui | Si plusieurs zones dérivent ensemble, vérifier caméra et repère avant le tissu |
| Posture, gravité ou précharge | Même angle final obtenu lentement puis rapidement, repos avant et après | Séparer déformation statique, dépassement transitoire et retour à l’équilibre |
| Excitation ou matériau | Même sujet, même tenue, plusieurs amplitudes et cadences croisées. Réserver une combinaison entière | Un profil fixe doit prédire la réponse sous la nouvelle commande mesurée |
| Vêtement ou peau | Apparier les commandes et distinguer points sur peau, tissu textile et bord du vêtement | Un textile qui glisse exige un suivi distinct. Un masque textile seul ne permet pas de mesurer la peau sous-jacente |
| Activation ou fatigue | Répéter une condition témoin au début et à la fin, alterner l’ordre, enregistrer repos et effort | Sans EMG ou contrôle indépendant, garder l’activation comme hypothèse |
| Glissement ou onde | Comparer lignes de points matériels et silhouettes, puis inverser la direction de l’impulsion sur le proxy | Une onde exige un retard spatial reproductible dépassant l’incertitude de synchronisation |
| Appui ou propriété interne | Tenir compte du support, de sa raideur, de l’aire de contact et de la force | Sans force ou géométrie interne, limiter la sortie à la réponse apparente |

**Exemple de confusion à conserver.** Dans [l’étude sur la colonne](https://doi.org/10.1002/ejsc.12290), une seule femme de 74,6 kg court à 3,40, 3,27 et 3,14 m/s selon le maintien. Comparer d’abord ces essais tels qu’enregistrés. Rejouer ensuite une seule trajectoire de thorax avec différentes contraintes de maintien pour isoler leur effet dans le modèle. Ce second contraste reste simulé. Chez [Hui](https://doi.org/10.1177/15589250251333421), le soutien-gorge souple sert d’approximation à une condition sans maintien. Conserver cette catégorie à part.

## Fiche minimale à renseigner pour chaque nouvelle prise

1. **Sujet et séance** — identifiant pseudonyme, taille, masse et date de mesure, morphologie locale, côté, version du proxy et méthode d’estimation des épaisseurs. Conserver séparément mesure, estimation et inconnue. Données individuelles hors dépôt.
2. **Conditions aux limites** — tenue par zone, taille et ajustement, maintien, pression si mesurée, chaussures, sol, pente, charge externe, appuis, contacts, respiration et état de départ. Distinguer libre, couvert, comprimé et occulté.
3. **Commande réelle** — tâche, plan du geste, amplitude, vitesse, cadence avec définition de l’événement compté, accélérations du segment, rotation, durée d’appui, phase du cycle, ordre, répétition, fatigue et récupération. Conserver consigne et réalisation séparément.
4. **Instrument** — caméra, focale, échelle, exposition, horodatage réel, images perdues, synchronisation, filtre et déphasage. Relier chaque point à son support et à la version de la segmentation. Préserver les données brutes.
5. **Décision** — déclarer la variable modifiée, les variables appariées, les facteurs inconnus et le geste réservé avant ajustement. Répéter le témoin pour estimer le bruit. Sur support visible commun, publier couverture, erreur par axe, amplitude, phase, profils et incertitude entre prises. Comparer les modèles sur le même sujet puis sur des sujets réservés, sans compter les images voisines comme des personnes distinctes.

Une région sans référence reste testable avec répétitions, contrôles synthétiques et trajectoires projetées. Reporter « non identifiable » si plusieurs jeux de paramètres restent compatibles. Conserver alors la valeur générique avec sa provenance, sans créer une carte individuelle artificiellement précise.
