# Bilan de la refonte Streamlit 1.3.0

Périmètre : interface métier Streamlit, modules de lecture et de visualisation, dépendances directes, image du dashboard et prévisualisation isolée. Aucun déploiement de production n'est déclenché. Les commandes de déploiement et de retour arrière figurent dans `../README.md`.

## Données effectivement disponibles

| Indicateur de référence | Valeur |
|---|---:|
| Courses nettoyées, janvier–mars 2025 | 10 628 641 |
| Agrégats horaires Blue | 315 546 lignes |
| Agrégats horaires Green | 315 546 lignes |
| Prévisions enregistrées | 44 520 couples zone–heure |
| Horizon de prévision | 168 heures, 1er–7 avril 2025 |
| Zones du référentiel | 265 |
| Zones de départ actives sur tout l'historique | 261 |
| Géométrie officielle téléchargée | 263 entités, 260 identifiants distincts |
| Lignes reçues avant nettoyage | 11 198 026 |
| Lignes rejetées | 569 385 |
| MAE modèle / baseline | 3,748234 / 4,374551 courses par zone–heure |
| RMSE modèle / baseline | 11,082685 / 12,990236 courses par zone–heure |

Les scores sont archivés sur le test du 25–31 mars 2025. Les prévisions sont des prévisions historiques d'avril 2025 et ne concernent pas la semaine actuelle. Les filtres n'inventent pas de scores ML locaux ni de qualité par zone lorsque ces mesures ne sont pas disponibles.

## Preuves automatisées

- `tests.json` : sept tests de calcul/géométrie ; rendu des cinq vues en Blue et Green ; filtres comparés à une requête SQL indépendante ; filtre vide ; prévision mono-zone sur 168 heures ; base indisponible et schéma invalide.
- `warehouse_before` et `warehouse_after` dans ce même fichier : égalité des nombres de courses, lignes Blue/Green, prévisions et bilans qualité sur la copie restaurée.
- `database_read_only` : connexion et serveur PostgreSQL de laboratoire en lecture seule. Le volume utilisé est exclusivement le volume de restauration référencé par l'audit précédent.
- `before.json` et `production_services_unchanged` : identité et démarrage du dashboard existant inchangés ; tag dashboard 1.2.0 inchangé.
- `preview.json` : sonde réelle `/_stcore/health` et prévisualisation sur `http://localhost:18513`.
- `security.json` et `trivy-1.3.0.json` : scan du digest final ; comparer `image_id` avec `tests.json` et `preview.json`.

Les résultats d'une ancienne candidate ne valent pas validation d'une nouvelle image : seule la concordance finale des identifiants fait foi. Des essais AppTest limités à 1 Go ont dépassé leurs délais, y compris sans scan simultané. La séquence complète a ensuite réussi dans un banc isolé doté de 1,5 Go, avec un délai maximal de test de 180 secondes par vue. Ce budget concerne le banc AppTest ; la prévisualisation reste limitée à 768 Mo. Il ne constitue pas une garantie de temps de réponse ou de charge en production.

## Sécurité de l'image finale

Trivy 0.68.2, base mise à jour le **25 décembre 2026 à 19:14 UTC**, téléchargée le même jour à 21:13 UTC. Aucun résultat n'est masqué par un filtre `ignore-unfixed`.

| Sévérité | Occurrences |
|---|---:|
| CRITICAL | 0 |
| HIGH | 55 |
| MEDIUM | 91 |
| LOW | 70 |
| UNKNOWN | 29 |

Les 55 occurrences HIGH correspondent à **18 CVE distinctes**. Parmi elles, deux occurrences Python disposent d'un correctif indiqué par Trivy : `jaraco.context` 5.3.0 → 6.1.0 (CVE-2026-23949) et `wheel` 0.45.1 → 0.46.2 (CVE-2026-24049). Les 53 autres occurrences HIGH concernent des paquets Debian sans version corrigée indiquée dans ce scan. Aucune conclusion d'inexploitabilité n'est déduite.

**Statut : image scannée, avec réserves de sécurité ; pas de validation « zéro HIGH » ni « zéro HIGH corrigible ».** La refonte fonctionnelle ne constitue pas une acceptation de ces vulnérabilités. Une correction des composants Python embarqués devra utiliser une nouvelle candidate, être testée et rescannée ; les images 1.2.0 ne doivent pas être remplacées.

## Contrôle visuel et limites

La vue d'ensemble a été observée dans Edge sur la prévisualisation isolée. L'utilisateur a interrompu Computer Use avant le contrôle visuel de la carte. La troncature des KPI au zoom 125 % a été corrigée dans le CSS final ; ce dernier ajustement n'a pas été revu dans le navigateur après l'interruption. Les tests AppTest vérifient les éléments Streamlit et la sérialisation des cartes, pas l'accélération WebGL du poste de soutenance.

Le fond de carte est facultatif et dépend d'Internet ; les contours embarqués restent disponibles sans fond externe. Les identifiants 57, 104, 105, 264 et 265 ne sont pas présents dans la géométrie téléchargée et restent inclus dans les KPI. Les données sont celles des taxis jaunes TLC, pas l'ensemble de tous les modes de déplacement urbain.

Les configurations Kubernetes, Swarm, Airflow, Prometheus, Grafana et réseau ne font pas partie de cette correction. Aucun volume ni aucune donnée de production n'est supprimé ou modifié.
