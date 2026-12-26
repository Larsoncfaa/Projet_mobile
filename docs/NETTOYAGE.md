# Diagnostic et nettoyage du dépôt

Nettoyage effectué le 25 décembre 2026, après inspection des références dans les
scripts et des montages des 32 conteneurs alors actifs. Aucun service n'a été
arrêté, recréé ou redéployé pour ce nettoyage.

## Éléments supprimés

**79 fichiers dans 12 cibles, soit 12 959 781 octets (12,36 Mio).** Le détail par
chemin et le motif sont dans [nettoyage-resultats.json](nettoyage-resultats.json).

| Catégorie | Justification |
|---|---|
| Dix dossiers `__pycache__` / `.pytest_cache` | Bytecode et état de tests régénérables ; aucun fichier source versionné |
| `.security-work/cache/fanal/` | Cache intermédiaire des analyses de couches Trivy ; non monté par un conteneur actif |
| `.foundation-work/dashboard-redesign/taxi_zones_download.geojson` | Copie strictement identique par SHA-256 à `dashboard/assets/taxi_zones.geojson`, conservé avec sa provenance |

Les bases de vulnérabilités Trivy ne sont pas supprimées avec Fanal. Les nouvelles
règles `.gitignore` excluent aussi les caches pytest, mypy et Ruff.

## Éléments conservés après diagnostic

| Dossier | Volume logique observé, environ | Motif de conservation |
|---|---:|---|
| `.foundation-work/` | 5,51 Go | Sauvegardes restaurables, identités privées, dépendances de scripts, preuves et cache Trivy récent |
| `.security-work/` | 3,62 Go avant nettoyage | Bases Trivy utilisées notamment par les scripts avec `--skip-db-update` ; leur suppression casserait les scans hors ligne |
| `.kind-lab/` | 2,86 Go | Kubeconfig, certificats, outils et archives d'images utiles aux imports et reprises Kubernetes |
| `.venv/` | 0,54 Go | Dépendances Python déjà installées |
| `.tools/` | 10,84 Mo | Binaire Kind utilisé par le laboratoire |
| `.grafana-diagnostic/` | 79 Ko | Petits scripts et traces de diagnostic historiques ; leur caractère jetable n'est pas établi pour toutes les opérations |
| `docs/`, `security/reports/`, `dashboard/validation/` | Faible devant les sauvegardes | Preuves chiffrées nécessaires au rapport et à la soutenance |
| Sources, `config/`, `airflow/`, `k8s/`, `swarm/`, `monitoring/`, `lab/` | — | Code, déploiements et scénarios encore référencés |

Les mesures sont les tailles logiques des fichiers, exprimées ici en unités
décimales pour l'inventaire ; l'espace physique réellement rendu au disque peut
différer. Les volumes Docker et les données métier n'ont pas été mesurés ou
nettoyés par cette opération. Aucune clé, sauvegarde, donnée brute/nettoyée ou
image auditée n'est supprimée.

## Nettoyage reproductible

Depuis la racine du dépôt dans PowerShell :

```powershell
.\scripts\Clean-Workspace.ps1          # diagnostic, sans suppression
.\scripts\Clean-Workspace.ps1 -Apply   # suppression limitée aux catégories vérifiées
```

Le script vérifie que chaque cible reste sous la racine du projet, refuse les
liens/jonctions et les fichiers versionnés, préserve les répertoires de données
et les dépendances, et contrôle les montages avant de retirer Fanal. Le doublon
GeoJSON n'est retiré que si les empreintes correspondent. Il n'exécute aucune
commande Docker de suppression, d'arrêt ou de redéploiement.

Un dossier volumineux, ancien ou ignoré par Git n'est pas automatiquement inutile.
Le nettoyage reste volontairement limité aux éléments dont le retrait a pu être
justifié sans compromettre la démonstration.

## Vérifications après nettoyage

| Contrôle | Résultat |
|---|---|
| Syntaxe PowerShell du script | Valide |
| Configuration Compose avec `.env` et `config/release.env` | Valide, sans affichage des secrets |
| Dashboard existant, `8501/_stcore/health` | HTTP 200 |
| Prévisualisation, `18513/_stcore/health` | HTTP 200 |
| Grafana, `3000/api/health` | HTTP 200 |
| `airflow dags list-import-errors` | `No data found` : aucune erreur d'import |
| Fichiers versionnés supprimés, selon Git | Aucun |
| Second diagnostic du script, sans suppression | Zéro cible restante |

Le warning Airflow relatif au futur validateur StatsD est un avertissement de
dépréciation, distinct d'une erreur d'import ; aucune configuration de métriques
n'a été modifiée pour le masquer. Les nouvelles commandes de démarrage du README
ont été vérifiées contre l'aide Compose ; elles n'ont pas été exécutées pour
redémarrer les services en cours d'utilisation.
