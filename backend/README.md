# Sublytic backend

API FastAPI + PostgreSQL pour le frontend Sublytic.

Le code est volontairement simple :

- `app/main.py` : démarrage de l'API
- `app/models.py` : tables PostgreSQL
- `app/schemas.py` : données reçues et renvoyées
- `app/services.py` : calculs (statuts, KPI, cohortes)
- `app/routers/` : une famille d'URL par dossier métier
- `app/seed.py` : 60 apprenants, conversations, échéances et paiements réalistes

## 1. Lancer PostgreSQL

Le `docker-compose.yml` démarre une base dédiée sur le port **5437**.

```bash
docker compose up -d
```

## 2. Installer et lancer l'API

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload --port 8000
```

Documentation interactive : http://localhost:8000/docs

## Endpoints principaux

| Méthode | URL | Rôle |
|---|---|---|
| GET | `/api/health` | Vérifier que l'API répond |
| GET | `/api/subscribers` | Liste des abonnés |
| POST | `/api/subscribers` | Ajouter un abonné |
| POST | `/api/subscribers/{id}/manage` | Changer de formule, renouveler, résilier |
| GET | `/api/plans` | Formules et tarifs |
| PUT | `/api/plans/{name}` | Modifier un tarif |
| GET/POST | `/api/invoices` | Échéances |
| GET/POST | `/api/payments` | Encaissements |
| GET | `/api/analytics/overview` | KPI, séries, expirations |
| GET | `/api/analytics/cohorts` | Rétention par cohorte |
| GET | `/api/conversations` | Conversations WhatsApp |
| POST | `/api/subscribers/{id}/messages` | Envoyer un message |
| POST | `/api/ai/ask` | Réponse IA de démonstration |
| GET | `/api/reports/subscribers.csv` | Export CSV |
| GET | `/api/reports/backup` | Sauvegarde JSON |
| GET | `/api/journal` | Historique des opérations |
| GET | `/api/reminders` | Expirations à rappeler sous 7 jours |
| GET | `/api/analytics/summary` | Recettes, soldes et KPI admin |
| POST | `/api/admin/simulate` | Simulation de tarif |

Le frontend Vite appelle cette API. Démarrez PostgreSQL et FastAPI, puis `npm run dev` dans `frontend/`.
