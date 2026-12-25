# Analyse de sécurité Mobility

Finalisation phase F : [audit final](reports/FINAL_AUDIT.md),
[JSON dédupliqué](reports/final-audit.json), [causes des deux blocages](reports/availability-final.json).
25/27 références analysées ; la politique CI reste en échec. Le script
`python -B scripts/finalize_trivy.py` réessaie les blocages et les nouvelles images
du laboratoire sans mise à niveau automatique. Les anciens rapports complets
restent datés de leur exécution, pas présentés comme des analyses toutes relancées.

Trivy est fixé à `aquasec/trivy:0.68.2`. Les rapports sont filtrés avant écriture :
aucune valeur de secret, Match, Code, CauseMetadata, extrait ou variable
résolue Compose n'est conservé. Les stdout JSON bruts de scan sont lus seulement
en mémoire. Ne pas ajouter une sortie brute `--output` pour le scan de secrets.

## Relancer sous PowerShell

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/Invoke-SecurityScan.ps1 -TimeoutMinutes 15
# Mode de reprise : conserve aussi les blocages précédents tant que la référence
# et son identité locale sont inchangées. Retirer -Resume pour retenter ces scans.
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/Invoke-SecurityScan.ps1 -Resume
# Reprendre tout en retentant les résultats bloqués :
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/Invoke-SecurityScan.ps1 -Resume -RetryBlocked
# Future porte CI (échoue si le scan est incomplet ou la politique violée) :
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/Invoke-SecurityScan.ps1 -FailOnPolicy
```

Prérequis : Docker, Python 3.11+ et accès réseau aux registres/DB Trivy. Le cache
local ignoré par Git est `.security-work/cache`. Il peut être volumineux (plusieurs
Go). Ne pas scanner sur un runner partagé non isolé : le scanner image accède au
socket Docker et, malgré le montage ro, cela représente un accès privilégié au
daemon. Le scanner ne monte pas `.env` ni les volumes applicatifs. Il ne démarre,
ne reconstruit et ne modifie aucune image analysée.

## Couverture et rapports

`reports/inventory.json` déduplique les images Compose résolues (profil pipeline
inclus), les manifests Swarm/Kubernetes, les FROM Dockerfiles et le scanner. Les
références et identités/digests sont enregistrées sans exporter `compose config`
complet. Les stages Dockerfile builder/runtime ne sont pas des images externes. Une image
déployée qui diffère du tag déclaré est aussi inventoriée par son ID et analysée
via un export temporaire de cette image exacte, sans la démarrer.
Une image locale est analysée via le daemon ; une référence non locale est tentée
via registre. Une image non analysable est marquée **blocked**, jamais saine.
Une référence Swarm/Kubernetes peut donc être bloquée sans bloquer l'usage des
images Compose déjà présentes. Les tags flottants sont signalés, pas modifiés.

Chaque image possède un JSON et un Markdown (occurrences package/advisory).
`summary.json` et `SUMMARY.md` agrègent par image/gravité : total, correctif publié
(`FixedVersion` renseigné) et sans correctif. Les comptes ne sont pas des CVE uniques
et ne prouvent pas l'exploitabilité. Le correctif annoncé doit être évalué dans
les contraintes de la distribution et des dépendances applicatives.

Les mauvaises configurations Dockerfiles et Kubernetes sont analysées par Trivy.
Trivy 0.68.2 n'inclut **pas** de scanner Compose natif : les fichiers Compose/Swarm
sont fournis au scan de configuration, mais ne bénéficient pas des contrôles K8s.
`check_compose_security.py` complète explicitement cette limite avec les contrôles
services privilégiés, root, socket, filesystem hôte, capacités, tags et ports. Ces
résultats distincts `compose-checks.*` ne sont pas présentés comme issus de Trivy.
Les valeurs d'environnement sont traitées uniquement en mémoire, jamais écrites.

`secrets.json` concerne exclusivement le contenu courant des fichiers suivis par
`git ls-files` : pas l'historique Git, pas les fichiers non suivis, pas `.env` sauf
s'il était lui-même suivi. Les nouvelles configurations non encore suivies doivent
être ajoutées à l'index par leur propriétaire pour entrer dans ce périmètre lors
un prochain scan ; aucun ajout Git ni commit n'est effectué automatiquement.
Une détection peut être un faux positif : examiner localement sans copier la valeur
dans les tickets. Pour un vrai secret, révoquer/rotater puis traiter l'historique
selon la procédure de l'équipe. Ne jamais considérer une simple suppression du
fichier comme une révocation.

## Mesures proposées, sans modification automatique des autres services

1. Traiter en priorité les CRITICAL/HIGH avec correctif publié : reconstruire les
   images métier à partir des bases corrigées et mettre à jour les dépendances
   via les propriétaires, en gardant les contraintes Airflow et les tests métier.
2. Pour chaque CRITICAL/HIGH sans correctif : documenter exposition, propriétaire,
   mitigation et date de revue. Réduire l'exposition réseau et les privilèges ; ne
   pas faire disparaître ces lignes avec `--ignore-unfixed`.
3. Faire revoir les accès Docker Airflow/cAdvisor, les ports publics, les tags
   flottants et les droits des services. Ils sont préexistants et restent inchangés.
4. Les outils de sécurité et nouvelles images de supervision sont eux-mêmes dans
   l'inventaire : leurs vulnérabilités doivent aussi être traitées. Une version
   fixe assure la reproductibilité, pas l'absence de vulnérabilités.
5. Épingler les digests approuvés après validation, tester régulièrement des
   versions corrigées, vérifier la provenance des images et protéger les registres.

## Politique pour la future CI/CD

`ci-policy.json` définit les règles proposées, sans modifier la CI existante :
scan incomplet bloquant, secrets bloquants, vulnérabilités CRITICAL/HIGH corrigibles
bloquantes et mauvaises configurations CRITICAL/HIGH bloquantes. Les contrôles
Compose complémentaires sont inclus dans la décision du script. Toute exception
future doit cibler advisory/règle et digest, avec propriétaire, justification et
expiration. Aucune exception globale ni auto-acceptation du stock existant.
Conserver les rapports filtrés 30 jours dans un espace à accès restreint. Garder
les credentials de registre dans le gestionnaire de secrets CI ; ce script ne
monte pas la configuration Docker personnelle dans le scanner.
