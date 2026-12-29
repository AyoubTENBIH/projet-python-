# Sublytic backend

API FastAPI + PostgreSQL pour le frontend Sublytic.

Le code est volontairement simple :

- `app/main.py` : démarrage de l'API
- `app/models.py` : tables PostgreSQL
- `app/schemas.py` : données reçues et renvoyées
- `app/services.py` : calculs (statuts, KPI, cohortes)
- `app/routers/` : une famille d'URL par dossier métier
- `app/seed.py` : 60 apprenants, conversations, échéances et paiements réalistes
- `app/whatsapp.py` : liaison avec le moteur WhatsApp, contexte des conversations et envoi des campagnes
- `app/ai.py` : génération des réponses IA à partir du contexte enregistré
- `whatsapp-engine/` : moteur Node.js (whatsapp-web.js) pour la connexion réelle par QR code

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

## 3. Module WhatsApp

Sans le moteur, les messages et les campagnes fonctionnent en **mode démo** : ils sont seulement enregistrés dans PostgreSQL.

Pour un envoi réel :

```bash
cd whatsapp-engine
npm install
copy .env.example .env
npm start
```

Dans l'application, ouvrez **Settings**, cliquez sur **Connecter WhatsApp** et scannez le QR code. Déconnexion et logout sont aussi dans Settings.
Les contacts s'ajoutent un par un, depuis les abonnés, ou avec un fichier CSV / Excel (`nom`, `telephone`).
Seuls les messages échangés après la connexion sont enregistrés. Les contacts restent dans PostgreSQL après la déconnexion.
Cochez **Envoi réel** pour envoyer de vrais messages aux abonnés.
Les numéros de démonstration peuvent appartenir à de vraies personnes : remplacez-les avant tout envoi réel.

Les campagnes envoient un message toutes les `WHATSAPP_DELAY_SECONDS` secondes et se mettent en pause au-delà de `WHATSAPP_MAX_PER_HOUR`.
Un abonné qui répond « STOP » est exclu des campagnes suivantes.

## 4. Brancher une API IA

1. Créez une clé Gemini sur https://aistudio.google.com/apikey. Collez-la dans **Settings → Jeton IA**, ou dans `AI_API_KEY` du fichier `.env`. Ne publiez pas cette clé.
2. Dans **Settings**, choisissez Google Gemini et le modèle `gemini-3.5-flash-lite`.
3. Activez la réponse automatique. L'IA répond seulement aux abonnés enregistrés, à partir des derniers échanges, puis un conseiller reprend la conversation. Les autres messages reçus sur le numéro lié restent sans réponse automatique. Si la session WhatsApp s'interrompt, le moteur se reconnecte et récupère la réponse de l'abonné.
4. La page **AI Assistant** utilise la même API. Elle envoie les chiffres d'abonnement, les formules et les abonnés à suivre, puis affiche la réponse du modèle.

Les nouvelles clés Gemini commencent par `AQ.` et doivent rester privées. Une clé affichée dans une capture peut être refusée par Google.

Tables associées : `conversations` (contexte de chaque abonné), `ai_settings` (réglages) et `ai_interactions` (historique des réponses).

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
| GET | `/api/whatsapp/status` | État de la session WhatsApp |
| POST | `/api/whatsapp/connect` | Démarrer la session et obtenir le QR code |
| POST | `/api/whatsapp/contacts` | Ajouter un contact |
| POST | `/api/whatsapp/contacts/import` | Importer des contacts CSV ou Excel |
| GET | `/api/whatsapp/contacts` | Contacts WhatsApp enregistrés |
| GET/POST | `/api/campaigns` | Campagnes d'envoi groupé |
| POST | `/api/campaigns/{id}/launch` | Lancer une campagne (`pause`, `resume`, `cancel`) |
| GET/POST | `/api/templates` | Modèles de messages |
| GET/PUT | `/api/subscribers/{id}/context` | Contexte d'une conversation |
| POST | `/api/subscribers/{id}/ai-reply` | Proposer une réponse IA |
| GET/PUT | `/api/ai/settings` | Réglages de l'IA |
| POST | `/api/ai/ask` | Question à l'assistant, avec les données d'abonnement et l'API IA configurée |
| GET | `/api/reports/subscribers.csv` | Export CSV |
| GET | `/api/reports/backup` | Sauvegarde JSON |
| GET | `/api/journal` | Historique des opérations |
| GET | `/api/reminders` | Expirations à rappeler sous 7 jours |
| GET | `/api/analytics/summary` | Recettes, soldes et KPI admin |
| POST | `/api/admin/simulate` | Simulation de tarif |

Le frontend Vite appelle cette API. Démarrez PostgreSQL et FastAPI, puis `npm run dev` dans `frontend/`.
