# Observatoire Streamlit · version 1.3.0

Cette version refond uniquement l'interface métier et son image Docker. Le dashboard en place reste actif. Aucun déploiement Kubernetes ou Swarm n'est effectué par les outils de cette version.

## Prévisualisation isolée

Ouvrir **http://localhost:18513**. Le port habituel du dashboard reste inchangé.

La prévisualisation utilise `mobility-ui13-preview` et la copie PostgreSQL restaurée `mobility-ui13-postgres`, sur le réseau de laboratoire **déjà existant** `mobility-foundation-test`. PostgreSQL et les connexions du dashboard imposent les transactions en lecture seule. Les identifiants sont conservés dans `.foundation-work/dashboard-redesign/ui.env` (ignoré par Git), jamais dans les preuves publiques.

Pour reprendre une prévisualisation arrêtée :

```powershell
Set-Location C:\Users\LENOVO\Documents\Projet_mobile
docker start mobility-ui13-postgres mobility-ui13-preview
Invoke-WebRequest http://localhost:18513/_stcore/health -UseBasicParsing
Start-Process http://localhost:18513
```

Pour libérer les ressources après la soutenance, arrêter uniquement ces deux conteneurs, sans supprimer de volume :

```powershell
docker stop mobility-ui13-preview mobility-ui13-postgres
```

## Parcours métier

1. **Vue d'ensemble** : courses, tarif en USD, durée en minutes, zones actives, tendance quotidienne et principaux pôles de départ.
2. **Temporalité** : granularité jour/heure, volumes, matrice jour/heure et moyennes pondérées.
3. **Territoires** : vrais contours NYC TLC, survol, zoom, indicateur cartographique, classement et export CSV. Le fond de carte Internet est facultatif ; les polygones sont embarqués.
4. **Prévisions** : sept jours du **1er au 7 avril 2025**, modèle et baseline ; comparaison facultative avec les sept jours historiques précédents à leurs vraies dates. Ces prévisions ne concernent **pas la semaine actuelle**.
5. **Modèle & qualité** : MAE, RMSE, comparaison à la baseline, protocole archivé, volumes reçus/acceptés/rejetés, taux mensuels et motifs de rejet.

Filtres communs : période historique, secteur, service, zones de départ, jours ouvrés/week-end et plage horaire. Passer de **Blue** à **Green** dans la barre latérale ajoute le pourboire moyen renseigné et son indicateur cartographique. La sélection de l'interface ne modifie ni les tables ni le routage Blue/Green de l'infrastructure. `AGG_SCHEMA` fixe le choix initial.

## Exactitude et limites

- Toutes les lignes horaires sont lues ; l'ancienne limite de 10 000 lignes ne borne plus les KPI. Les moyennes tarif/durée sont pondérées par le nombre de courses.
- Les pourboires Green utilisent les agrégats lorsque le bilan qualité atteste zéro pourboire manquant, que le manifeste Green correspond à celui du nettoyage et que les volumes concordent. Sinon, une requête de somme et de comptage des pourboires non NULL est utilisée. Cette lecture détaillée peut dépasser le délai de 30 secondes : l'indicateur devient alors indisponible avec un avertissement, sans estimation inventée.
- Les scores ML sont les scores **globaux** archivés sur le test du 25 au 31 mars 2025, en courses par zone et par heure. Ils ne sont pas des scores recalculés pour les filtres de l'interface.
- La qualité décrit les **fichiers mensuels complets** intersectant la période historique. Les rejets ne disposent pas de ventilation par zone/heure. Le taux global est le ratio des sommes, pas la moyenne des taux mensuels.
- Le filtre de période historique ne déplace pas l'horizon de prévision ; les filtres de zones, jours et heures s'appliquent aux prévisions. Aucune observation d'avril ni intervalle de confiance n'est disponible.
- La source géographique officielle téléchargée contient 263 entités et **260 identifiants distincts** ; 57, 104, 105, 264 et 265 ne sont pas présents. Les fragments d'un même identifiant gardent la même valeur. Les zones non cartographiables restent incluses dans les KPI. Aucun rapprochement géographique approximatif n'est effectué. Source, empreinte et date de téléchargement : `assets/provenance.json`.
- Les heures sont les heures civiles locales TLC de New York, sans fuseau explicite dans les timestamps de l'entrepôt. Aucun ajustement DST ou fuseau navigateur n'est inventé.
- Le cache des lectures est de cinq minutes. Le bouton d'actualisation ne vide que le cache du dashboard.
- `/_stcore/health` reste une sonde de vie Streamlit. Une base inaccessible est signalée dans l'interface ; la sonde ne prétend pas tester les données.

## Fichiers de cette version

| Fichier | Rôle |
|---|---|
| `app.py` | Navigation et vues métier |
| `data_access.py` | Lectures SQL, filtres et calculs |
| `visuals.py`, `ui.py` | Graphiques Altair, carte Pydeck et présentation responsive |
| `.streamlit/config.toml` | Thème local, télémétrie désactivée |
| `assets/taxi_zones.geojson`, `assets/provenance.json` | Contours officiels et provenance |
| `requirements.txt` | Versions des dépendances directes, dont Altair et Pydeck |
| `../docker/Dockerfile.dashboard` | Image non root, modules et assets, sonde HTTP |
| `tests/` | Calculs, rendu réel et états d'indisponibilité |
| `validate_release.py`, `validation/` | Vérifications isolées et preuves |
| `compose.ui13.yaml` | Sélection explicite de l'image du seul dashboard |

## Tests et scan reproductibles

Les commandes suivantes supposent Docker Desktop, le réseau de laboratoire existant, le volume de restauration référencé dans `docs/foundations-backup-results.json` et ses identifiants locaux. Elles ne créent aucun réseau, ne lancent aucun pipeline et ne restaurent aucune donnée par-dessus la production.

```powershell
python dashboard/validate_release.py test
python dashboard/validate_release.py scan
```

Les résultats faisant foi sont dans `validation/tests.json`, `validation/preview.json` et `validation/security.json`. Le détail Trivy nettoyé est dans `validation/trivy-1.3.0.json`. Comparer les `image_id` : le scan et les tests doivent désigner exactement la même image. Un scan exécuté n'implique pas l'absence de vulnérabilités ; consulter les niveaux et les correctifs disponibles.

Le contrôle visuel de la vue d'ensemble a été effectué dans Edge ; l'utilisateur a ensuite interrompu Computer Use. L'ajustement responsive final est couvert par les tests de rendu Streamlit, sans nouvelle inspection visuelle du navigateur. La cartographie WebGL et l'affichage du fond Internet restent à confirmer dans le navigateur utilisé pour la soutenance.

## Déploiement volontaire du seul dashboard Compose

**Ces commandes sont fournies pour une décision ultérieure ; elles ne sont pas exécutées automatiquement.** Les images 1.2.0 restent intactes. Le tag dédié à l'interface est `localhost:5001/mobility-dashboard:1.3.0`.

```powershell
Set-Location C:\Users\LENOVO\Documents\Projet_mobile
# Publication facultative vers le registre local ; aucun déploiement.
docker push localhost:5001/mobility-dashboard:1.3.0

# Déploiement explicite : seul le conteneur dashboard est remplacé.
docker compose -f compose.yaml -f dashboard/compose.ui13.yaml up -d --no-deps --no-build dashboard
Invoke-WebRequest http://localhost:8501/_stcore/health -UseBasicParsing
```

Revenir à l'image déjà auditée, sans changer `.env` ni les autres services :

```powershell
# Pour le retour arrière, sélectionner explicitement 1.2.0 dans un override temporaire.
@'
services:
  dashboard:
    image: localhost:5001/mobility-dashboard:1.2.0
'@ | Set-Content -Encoding utf8 .foundation-work/dashboard-redesign/rollback.yaml
docker compose -f compose.yaml -f .foundation-work/dashboard-redesign/rollback.yaml up -d --no-deps --no-build dashboard
```

Ne pas exécuter de `down`, de nettoyage de volumes, de relance des dépendances, de `kubectl apply` ou de mise à jour Swarm pour cette version. Les manifests et configurations Kubernetes, Swarm, Airflow, Prometheus, Grafana et réseau ne sont pas modifiés.
