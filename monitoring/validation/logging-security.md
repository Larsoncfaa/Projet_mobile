# Validation de la centralisation des logs et de l'analyse de sécurité

Date : 25 décembre 2026. Aucun service existant redémarré, aucun DAG déclenché,
aucun déploiement métier/Swarm/Kubernetes modifié et aucun commit créé.
Les seuls conteneurs démarrés sont des outils et instances temporaires de test.

## Résultats réels

| Contrôle | Résultat |
| --- | --- |
| Images Loki/Alloy/Trivy et proxy à digest fixe | disponibles, exécutées ; digests dans logging-native.json |
| Loki `-verify-config` | PASS |
| Alloy `validate` | PASS |
| Syntaxe proxy Python dans son image non privilégiée | PASS |
| Docker et fichiers Airflow synthétiques vers Alloy/Loki | PASS |
| Recherche réelle Loki et cinq requêtes du dashboard | PASS |
| Autre projet exclu, niveaux normalisés, labels bornés | PASS |
| Message de tâche canonique présent une seule fois | PASS |
| Positions après redémarrage de l'Alloy temporaire | PASS |
| Secret factice filtré avant écriture Loki | PASS |
| Proxy refuse écritures/autres projets et masque Env/Args/Mounts | PASS |
| UID Alloy 473:0 sur logs Airflow existants (métadonnées seulement) | 17 fichiers sur 17 accessibles, contenu non lu |
| Grafana 13.4.1 neuf, copie de base et UID arbitraire | 6 démarrages réussis, UID stables |
| Quatre dashboards provisionnés et proxies Prometheus/Alertmanager/Loki | PASS à chaque démarrage |
| Trivy images | 23 références analysées sur 25 ; 2 blocages explicites |
| Trivy secrets | 52 fichiers suivis, 0 détection ; valeurs/extraits jamais écrits |
| Trivy Dockerfile/Kubernetes | 75 mauvaises configurations |
| Compose, contrôles complémentaires distincts | 55 observations |
| Test de filtrage des rapports avec secret factice | PASS |
| Future porte CI | rejet attendu, exit 1, politique non satisfaite |
| JSON rapports et absence de champs Match/Code/CauseMetadata/Content/Env | PASS |
| `docker compose config -q` | PASS |
| `git diff --check` | PASS |

Les fichiers faisant foi sont `logging-native.json`, `logging-integration.json`,
`grafana-logging-startup.json`, `security-validation.json` et
`../../security/reports/summary.json`. L'ancien rapport Grafana de la phase
précédente est conservé séparément.

## Résultats de sécurité et limites

Parmi les références effectivement analysées, 282 occurrences CRITICAL et 5 217
HIGH sont rapportées ; 255 CRITICAL et 4 060 HIGH ont un correctif publié selon
la base Trivy utilisée. Ce sont des occurrences par image/paquet/advisory, avec
recouvrement entre images et références de même contenu, pas des CVE uniques.
La synthèse par image et gravité, y compris sans correctif, se trouve dans
`../../security/reports/SUMMARY.md`. Base de vulnérabilités mise à jour le
24 décembre 2026 à 19:11 UTC, métadonnées conservées dans `database.json`.

Blocages non contournés :

1. `quay.io/minio/minio:RELEASE.2025-02-07T23-21-09Z`, référence du Swarm
   préexistant, est introuvable dans le registre. Le déploiement reste inchangé.
   MinIO Compose `netvark/minio:20260213` a bien été analysé.
2. Le conteneur dashboard existant référence l'ancienne image
   `sha256:e5318009b9948faf932a5eaff1a1a972e682471187907910dbaee42bc69ab10f`.
   Le daemon répond `No such image` lors de son export. Cette image exacte n'est
   plus disponible, même si le conteneur continue à utiliser son filesystem.
   L'image métier déclarée `mobility-dashboard:1.0.0` a été analysée ; son résultat
   ne peut pas être appliqué à l'ancienne image par supposition.

La base Airflow distante avait initialement échoué au scan ; son manifeste était
disponible. Après téléchargement, son scan a réussi. La reprise a conservé les
scans déjà terminés et retenté les blocages. L'inventaire inclut donc aussi les
bases Dockerfile et l'écart entre image déclarée et image réellement déployée.

Trivy 0.68.2 ne scanne pas nativement les mauvaises configurations Compose.
Les contrôles complémentaires sont explicitement séparés ; cette limitation
n'est pas présentée comme une validation native Trivy de Compose.

## Sécurité et activation

La proposition initiale d'Alloy permanent en root a été refusée par la revue
automatique et abandonnée. La version validée utilise UID 473:0, cap_drop ALL et
un initialiseur sans réseau limité à CHOWN sur le seul nouveau volume Alloy.
Le proxy non privilégié ne transmet aucune configuration d'environnement Docker.
Le risque résiduel de son accès au socket reste documenté : un montage ro du
socket ne remplace pas une autorisation côté daemon. Les filtres de logs sont
conservateurs mais ne reconnaissent pas tous les secrets inconnus ; les applications
ne doivent pas en journaliser. Loki est accessible uniquement sur localhost et
le réseau monitoring ; prévoir authentification/TLS avant toute exposition distante.

Les copies SQLite locales et les exports temporaires de test ne sont pas inclus
dans Git ou les rapports. Les ressources Docker temporaires sont nettoyées ; les
volumes existants restent intacts. La nouvelle configuration Grafana est dans
`grafana/observability/` pour ne pas modifier les fichiers montés par l'instance
actuelle. Commandes d'activation : `../LOGGING.md`. Commandes Trivy, remédiations et
politique CI : `../../security/README.md`.
