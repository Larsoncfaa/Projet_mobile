# Sujet 2 — Observatoire de la mobilité urbaine
## Rôle 1 — Données et modèle

Ce dossier contient la partie données et modèle du pipeline. Les fichiers utilisés sont les courses Yellow Taxi de janvier, février et mars 2025 publiées par la [NYC Taxi & Limousine Commission](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page), plus la table Taxi Zone Lookup (265 zones).

Les autres rôles s'occupent des images Docker, de Compose, Swarm, Kubernetes, de la supervision et de la sécurité.

## Lancer le pipeline en local

Python 3.11 ou plus récent. Dans PowerShell :

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python run_local.py
```

Sous Linux ou macOS, activer l'environnement avec `source .venv/bin/activate`.

Le script télécharge environ 190 Mo de fichiers publics, nettoie les courses, produit les agrégats Blue et Green, entraîne le modèle, vérifie les sorties et génère les graphiques. Compter environ 1 Go de disque. Les données brutes ne sont pas versionnées ; `ingest.py` les récupère tout seul.

Chaque étape peut aussi être lancée seule :

```bash
python -m mobility.ingest
python -m mobility.clean
python -m mobility.aggregate
python -m mobility.train
python -m mobility.verify
python -m mobility.figures
python -m pytest -q
```

La période se change avec la variable `MONTHS` (exemple : `2025-01,2025-02,2025-03`). Les mois doivent être consécutifs, avec au moins 7 semaines d'historique. Le mode par défaut est `local`. Pour Green : `$env:AGG_SCHEMA="green"; python -m mobility.aggregate`. Les sorties locales vont dans `data/raw`, `data/clean`, `data/quality`, `data/blue`, `data/green` et `results`.

## Fichiers dans results/

- `metrics.json` : MAE, RMSE, découpage train / validation / test
- `model.joblib` : modèle réentraîné après l'évaluation
- `forecast.csv.gz` et `forecast.csv` : 44 520 prévisions du 1er au 7 avril 2025
- `evaluation.csv.gz` : réel et prédit du 25 au 31 mars
- `quality_2025Q1.csv` et `quality/*.json` : contrôles qualité par mois
- `blue_2025Q1.csv` et `green_2025Q1.csv` : agrégats horaires
- `source_manifest.json` : URL, taille, nombre de lignes et SHA-256 des sources
- `verification.json` : unicité, égalité Blue/Green, empreintes des sorties
- `figures/` : graphiques de qualité et d'évaluation
- `logs/` : traces des exécutions locales et des tests

## Contrat pour le groupe

| Tâche | Commande | Entrée | Sortie en mode service |
|---|---|---|---|
| ingest | `python -m mobility.ingest` | TLC ou `INPUT_DIR` | bucket MinIO `raw` |
| clean | `python -m mobility.clean` | MinIO `raw` | `mobility.clean_trips`, `mobility.quality`, `mobility.zones` |
| aggregate v1 | `python -m mobility.aggregate` | courses nettoyées | `blue.hourly_indicators` (`AGG_SCHEMA=blue`) |
| aggregate v2 | `python -m mobility.aggregate` | courses nettoyées | `green.hourly_indicators` (`AGG_SCHEMA=green`) |
| train | `python -m mobility.train` | schéma Blue ou Green | `mobility.forecasts`, `mobility.model_evaluations` |

L'ordre prévu est ingest, puis clean, puis aggregate, puis train. Le train peut être relancé chaque semaine. `FORECAST_ORIGIN` fixe l'origine de prévision. Les deux versions d'aggregate partagent le même code et écrivent dans deux schémas. Pour le Blue/Green, le dashboard doit lire le schéma actif. Ne pas renommer les tables sans prévenir le dashboard.

### Variables

Voir `.env.example`. Les scripts lisent l'environnement, pas le fichier `.env` tout seuls. Aucun mot de passe n'est écrit dans le code.

- `STORAGE_MODE=local` ou `service`
- `MONTHS=2025-01,2025-02,2025-03`
- `MINIO_ENDPOINT`, `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`, `MINIO_BUCKET`
- `DATABASE_URL` ou `POSTGRES_HOST` / `PORT` / `DB` / `USER` / `PASSWORD`
- `MIN_FARE`, `MAX_FARE`, `MAX_DURATION_MIN`, `BATCH_SIZE`
- `AGG_SCHEMA=blue` ou `green`
- `MODEL_THREADS`, `MODEL_VERSION`, `FORECAST_ORIGIN`
- `INPUT_DIR`, `DATA_DIR`, `RESULTS_DIR`, `TMPDIR`

`sql/init.sql` crée les tables. `sql/verify.sql` sert pour la démonstration : qualité, comparaison Blue/Green, nombre de prévisions. Les prévisions sont des nombres réels, pas des entiers.

## Qualité des données

Sur les trois mois : 11 198 026 lignes reçues, 10 628 641 acceptées, 569 385 rejetées (5,08 %).

Règles utilisées :

- pickup manquant ou hors du mois : rejet ; le dropoff peut dépasser la fin du mois si la durée est valide
- durée strictement positive et au plus 180 minutes
- distance finie et supérieure ou égale à 0 (une distance nulle est conservée)
- `fare_amount` entre 0 et 500 USD
- zones présentes dans Taxi Zone Lookup
- pourboire hors bornes mis à NULL, sans rejeter la course

Les causes de rejet sont exclusives, dans cet ordre. Le seuil d'alerte de 5 % est dépassé en février et en mars, surtout à cause des tarifs négatifs. Une course est identifiée par `(source_month, source_row)`. Relancer un mois remplace uniquement ce mois. Les agrégats sont calculés par zone et heure de départ. Blue et Green ont chacun 315 546 lignes et 10 628 641 courses. Green ajoute le pourboire moyen.

## Modèle de prévision

Cible : nombre de courses nettoyées par zone de départ et par heure. La grille couvre les 265 zones. Une case absente dans un mois traité vaut 0. Les horodatages TLC sont en heure civile de New York, sans fuseau.

Baseline : valeur de la même heure une semaine plus tôt, `y(t-168)`.
Modèle : `HistGradientBoostingRegressor`, perte Poisson, 160 itérations, `random_state=42`.
Variables : heure et jour de semaine (sin/cos), week-end, zone, retards 168, 336, 504 et 672 heures, moyenne et écart-type de ces retards, plus quelques retards voisins tous supérieurs ou égaux à 168 heures. La semaine prévue n'utilise donc pas ses propres observations.

Découpage :

- 1–28 janvier : historique pour les retards
- 29 janvier–17 mars : premier entraînement
- 18–24 mars : validation, choix du poids 0,75 modèle / 0,25 baseline
- 25–31 mars : test, non utilisé pour le choix
- ensuite réentraînement sur tout l'historique utile, puis prévision du 1–7 avril

| Modèle | MAE | RMSE |
|---|---:|---:|
| Baseline saisonnière | 4.3746 | 12.9902 |
| Gradient Boosting seul | 3.7862 | 11.3318 |
| Mélange 75 % / 25 % | 3.7482 | 11.0827 |

Le mélange gagne 14,32 % en MAE et 14,68 % en RMSE sur les 44 520 couples zone-heure de la dernière semaine, zéros compris. Les valeurs d'avril sont des prévisions, pas des observations. Il n'y a ni météo ni jours fériés dans le modèle. Les fichiers TLC sortent par mois : la fraîcheur de 26 h demandée plus tard dans le projet dépendra de la façon dont le groupe simulera l'arrivée des fichiers.

## Ce qui a été vérifié ici

- Pipeline local complet sur les 3 mois : oui
- 5 tests unitaires (nettoyage, moyenne pondérée, pas de fuite, métriques) : oui
- Relance locale : mêmes agrégats, mêmes prévisions, aucun doublon
- Mode service MinIO / PostgreSQL : le code et le SQL sont prêts, à brancher avec Compose. Le script `tests/service_smoke.py` est facultatif (`pgserver` et `moto`)
- Airflow, sauvegarde des volumes, bascule du dashboard et Grafana : rôles suivants
