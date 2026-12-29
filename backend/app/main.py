from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import models  # noqa: F401  — enregistre les tables avant create_all
from app.database import Base, SessionLocal, engine, migrate_messages
from app.routers import analytics, billing, messages, plans, reports, subscribers, whatsapp
from app.seed import seed_if_empty, seed_whatsapp
from app.whatsapp import pause_active_campaigns, start_inbox_watch


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Crée les tables puis ajoute les données de démonstration si besoin."""
    Base.metadata.create_all(bind=engine)
    migrate_messages()
    db = SessionLocal()
    try:
        seed_if_empty(db)
        seed_whatsapp(db)
    finally:
        db.close()
    pause_active_campaigns()
    start_inbox_watch()
    yield


app = FastAPI(title="SmartAbo API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:5174", "http://127.0.0.1:5174"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(subscribers.router)
app.include_router(plans.router)
app.include_router(billing.router)
app.include_router(analytics.router)
app.include_router(messages.router)
app.include_router(whatsapp.router)
app.include_router(reports.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "sublytic"}
