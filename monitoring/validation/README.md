# Compte rendu de validation

Validation réalisée le 25 décembre 2026, sans démarrage/redémarrage des services
existants, sans déclenchement de DAG, sans modification des déploiements Swarm/K8s.

- JSON : trois dashboards lus et validés, identifiants de panneaux uniques.
- API Prometheus : 36 expressions de panneaux/règles/audit acceptées ; sélecteurs
  des variables vérifiés. Résultats dans `latest-audit.json` (horodatage UTC).
- `promtool check config` : succès, inclut six règles.
- `promtool check rules` : succès, six règles.
- `promtool test rules` : succès, 18 scénarios (seuils, absences, timestamps, états
  DAG et collecteurs). Première exécution corrigée pour l'encodage des annotations.
- `amtool check-config` : succès, un receiver local sans destinataire.
- `docker compose config -q` : succès.
- `git diff --check` : succès.
- Image `prom/alertmanager:v0.28.1` : manifeste multiarchitecture vérifié et image
  téléchargée. Digest obtenu :
  `sha256:27c475db5fb156cab31d5c18a4251ac7ed567746a2483ff264516437a39b15ba`.

## Limites constatées

Les collecteurs existants répondent `up=1`. Le label SQL `dag_id` sera ajouté lors
de l'activation de la configuration ; les requêtes qui l'utilisent peuvent donc
être vides avant cette activation. Les labels cAdvisor projet/service Compose ont
été observés, y compris sur le conteneur de traitement `clean` lancé par Airflow.

Le timer du code Airflow 2.10.5 installé correspond au mapping StatsD existant.
L'API retourne un échantillon historique de compteur de durée pour `ingest` sur
sept jours, mais aucune série active de durée au moment de l'audit. La provenance
et le caractère réel de cet échantillon historique ne sont pas établis. Il faut
attendre une fin de tâche naturelle après la correction StatsD et examiner sum,
count et buckets. Aucun événement de test n'a été injecté dans les collecteurs.

L'affichage effectif Grafana et l'acheminement Prometheus → Alertmanager restent à
vérifier après activation par l'opérateur, car leur activation nécessiterait de
recréer des conteneurs existants, interdit dans cette intervention. Les validations
réalisées portent sur les fichiers et l'API Prometheus déjà accessible.

Les modifications préexistantes de `.env.example` et `airflow/Dockerfile` ont été
conservées ; aucun secret n'a été lu ou inclus dans ce rapport. Aucun commit créé.
