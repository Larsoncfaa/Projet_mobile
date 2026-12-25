# Projet_mobile — observatoire de la mobilité urbaine

Sujet 2 : données NYC Yellow Taxi, janvier à mars 2025. MinIO conserve les sources,
PostgreSQL les données nettoyées, agrégats et prévisions. Airflow orchestre les
traitements ; Streamlit et Grafana présentent les résultats et la supervision.

## Soutenance et preuves

- [Guide de démonstration de 20 minutes](docs/GUIDE_SOUTENANCE.md).
- [Bilan de conformité A à F](docs/BILAN_CONFORMITE_A_F.md).
- [Audit fonctionnel et technique détaillé](docs/AUDIT_FONCTIONNEL_TECHNIQUE.md).
- [Énoncé original de l’examen](README_ROLES_2_3.md).
- [Code métier et installation des dépendances](role1-mobilite/README.md).

Depuis cette racine, sur le poste préparé :

```powershell
python scripts/check_soutenance.py
docker compose ps
```

La livraison applicative est `1.2.0`. Les anciennes versions sont conservées.
Sur un poste neuf, préparer `.env` à partir de `.env.example`, construire ou
télécharger les images et initialiser les services. Ne jamais publier `.env`,
les kubeconfigs, les sauvegardes privées ou les clés générées.

## Environnements

- Compose est propriétaire des exécutions quotidiennes/hebdomadaires réelles.
- Le Swarm de soutenance est isolé dans cinq conteneurs `mobility-defense-*`.
  Utiliser `docker exec mobility-defense-m1 docker node ls`, pas le Swarm hôte.
- Kubernetes utilise uniquement `.kind-lab/mobility-lab.kubeconfig` et les
  compléments `lab/soutenance/`. Ses traitements de démonstration utilisent des
  données synthétiques ; ses CronJobs sont activés uniquement après validation
  de ces données, dans un entrepôt distinct de la production Compose.
- Les restaurations vérifiées ciblent exclusivement des volumes neufs. Les
  anciens scripts de restauration qui remplacent des volumes ne sont pas utilisés.

## Répartition à valider par le groupe

| Domaine de référence | Contenu |
|---|---|
| 1 | Données, qualité, agrégations et modèle |
| 2 | Images, Compose, réseaux, volumes et sauvegardes |
| 3 | Swarm, placement, secrets, panne et reprise |
| 4 | Kubernetes, HPA, persistance et déploiements |
| 5 | Supervision, alertes, logs et sécurité |

Les noms des étudiants et leurs contributions effectives doivent être renseignés
par le groupe. L’historique Git existant est conservé ; aucun auteur ou commit
collectif n’est inventé. Le rapport PDF de 12 à 20 pages reste à produire à partir
du bilan et des preuves, puis à valider avec le dépôt avant remise.
