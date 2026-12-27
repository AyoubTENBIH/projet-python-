# Sublytic frontend

React + Vite + Tailwind + Recharts + Lucide + React Router. Node.js 20.19+ recommended.

Le frontend lit et écrit les données via l'API FastAPI. Lancez d'abord le backend (`backend/README.md`), puis :

```bash
npm install
npm run dev
```

Ouvrez http://localhost:5173. Vite redirige `/api` vers http://127.0.0.1:8000.

Les 60 apprenants, conversations, échéances et paiements viennent de PostgreSQL. L'ajout, la gestion d'abonnement, WhatsApp, les paiements, les tarifs, les exports et l'assistant IA passent par le backend.
