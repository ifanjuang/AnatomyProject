# 9G — Passage en MetaHuman UE 5.9 : essais à faire

Note du 23 décembre 2026. **Statut : en attente, aucun de ces essais n’a été exécuté.** Voir aussi [9G / 9H — TOPOS, MetaHuman et atlas](9G_METAHUMAN_UV.md).

## But

Passer les têtes et corps reconstruits en MetaHuman UE 5.9, puis pouvoir y appliquer des morphs Daz (forme et détail, les oreilles n’étant qu’un exemple).

## Chaîne existante

| Étape | Outil | Où |
|---|---|---|
| Tête et corps | [atelier 3D](../tools/atelier_3d/README.md) | présent |
| Export **From Custom Mesh**, tête et corps (UE 5.8 ou plus) | [`export_metahuman.py`](../tools/atelier_3d/tete/export_metahuman.py) | présent |
| Conversion FLAME → topologie MetaHuman | [`topos_flame.py`](../tools/atelier_3d/tete/topos_flame.py) | présent |
| Préparation **From Template** | [`metahuman_template_handoff.py`](../generation/sharp2/metahuman_template_handoff.py) | présent |
| Morphs Daz sur un maillage OBJ | `tools/head_body/daz_morph.py` | PR #38, essayé sur maillages synthétiques seulement |

La qualification du rig dans Unreal reste à faire.

## Ordre des essais

Une seule personne, les mêmes photos pour tous les essais, une photo cachée gardée pour juger (`held_out.py`).

0. **Référence** : tête actuelle de l’atelier, erreur de contour sur la photo cachée, puis passage complet jusqu’au rig MetaHuman, sans morph.
1. **[MICA](https://github.com/Zielon/MICA)** : `pixel3dmm.py` lui fournit aujourd’hui une identité nulle et l’ignore (`ignore_mica=True`). Retrouver pourquoi, puis l’activer par une option, sans changer le comportement par défaut.
2. **[VHAP](https://github.com/ShenhanQian/VHAP)** : forme FLAME multi-vues, sur les mêmes photos ou une courte vidéo.
3. **[AutoHuman](https://github.com/yxuhan/AutoHuman)** ([article](https://arxiv.org/abs/2612.21482)) : vidéo de smartphone vers MetaHuman, installation isolée. Selon son README : UE 5.8 sous Windows, serveur Ubuntu ou WSL 2, 24 Go de VRAM (11 Go en mode réduit), GPL-3.0.
4. **Morphs Daz**, une fois connu ce que MetaHuman conserve.

À relever pour chacun : licence, durée, VRAM, erreur sur la photo cachée, captures de face et de profil.

En second rang : [SMIRK](https://github.com/georgeretsi/smirk) (séparer expression et forme), [DECA](https://github.com/YadiraF/DECA) (rides ; état non vérifié). La liste d’origine est [FLAME-Universe](https://github.com/TimoBolkart/FLAME-Universe).

## Morphs Daz

- Cible MetaHuman : ne pas passer en topologie Genesis 9.
- Forme : transfert possible. Les fichiers HD `.dhdm` ne sont pas lus ; les formules `.dsf` ne sont pas évaluées.
- Le détail ne passe que si le maillage cible est assez dense (FLAME : 5 023 sommets). Pores et rides fines relèvent plutôt des cartes de normales.
- À faire si les essais le justifient : correspondance G9 → cible calculée une fois et enregistrée, recalage repris de `gnm_flame.py`, curseurs dans l’atelier. [Diffeomorphic import_daz](https://github.com/Diffeomorphic/import_daz) sert de référence de comparaison.

## Gabarit Epic

[MetaHuman Conform Topology](https://www.fab.com/listings/98f7b49d-f5dc-45c4-b590-52dbb4f951c0) : têtes et corps FBX à la topologie et aux UV MetaHuman, sans rig, blendshapes ni LOD (d’après le résumé de la fiche, page non ouverte). Référence locale sous licence, hors dépôt. Exporter en OBJ pour le script de transfert.

## À vérifier

- Ce que MetaHuman adoucit d’une forme importée, selon **From Custom Mesh** ou **From Template**.
- Les fonctions de conformation propres à UE 5.9 (documentation Epic non consultée).
- Licence Daz : un [fil du forum Daz](https://www.daz3d.com/forums/discussion/484516/interactive-license) indique qu’une licence « Interactive » est requise quand un moteur de jeu charge les ressources de base. Le cas de morphs reportés sur un MetaHuman n’est pas tranché.

Règles : aucun fichier Daz ou Epic, aucune photo, sortie ou poids dans le dépôt ; environnements validés inchangés.
