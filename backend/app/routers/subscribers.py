from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import Plan, Subscriber
from app.schemas import SubscriberCreate, SubscriberManage
from app.services import add_history, display_status, load_subscriber, subscriber_to_dict, today

router = APIRouter(prefix="/api/subscribers", tags=["Abonnés"])


@router.get("")
def list_subscribers(q: str = "", plan: str = "", status: str = "", db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Subscriber)
        .options(selectinload(Subscriber.history), selectinload(Subscriber.messages))
        .order_by(Subscriber.id)
    ).all()
    result = [subscriber_to_dict(row) for row in rows]
    if q:
        result = [row for row in result if q.lower() in row["name"].lower()]
    if plan:
        result = [row for row in result if row["plan"] == plan]
    if status:
        result = [row for row in result if row["status"] == status]
    return result


@router.get("/{subscriber_id}")
def get_subscriber(subscriber_id: int, db: Session = Depends(get_db)):
    subscriber = load_subscriber(db, subscriber_id)
    if not subscriber:
        raise HTTPException(404, "Abonné introuvable")
    return subscriber_to_dict(subscriber)


@router.post("", status_code=201)
def create_subscriber(payload: SubscriberCreate, db: Session = Depends(get_db)):
    name = payload.name.strip()
    phone = payload.phone.strip()
    email = str(payload.email)
    if not name or not phone:
        raise HTTPException(400, "Le nom et le téléphone sont obligatoires")
    if not db.get(Plan, payload.plan):
        raise HTTPException(400, "Formule inconnue")
    if payload.end < today():
        raise HTTPException(400, "La date de fin doit être future")
    if db.scalar(select(Subscriber).where(Subscriber.email == email)):
        raise HTTPException(400, "Cet email existe déjà")

    subscriber = Subscriber(
        name=name,
        email=email,
        phone=phone,
        plan=payload.plan,
        start_date=today(),
        end_date=payload.end,
        status="Active",
    )
    db.add(subscriber)
    db.flush()
    add_history(db, subscriber, "First subscription")
    db.commit()
    return subscriber_to_dict(load_subscriber(db, subscriber.id))


@router.post("/{subscriber_id}/manage")
def manage_subscriber(subscriber_id: int, payload: SubscriberManage, db: Session = Depends(get_db)):
    subscriber = load_subscriber(db, subscriber_id)
    if not subscriber:
        raise HTTPException(404, "Abonné introuvable")
    if payload.action not in {"Change Plan", "Renew", "Cancel Subscription"}:
        raise HTTPException(400, "Action inconnue")
    if not db.get(Plan, payload.plan):
        raise HTTPException(400, "Formule inconnue")
    if payload.action == "Renew" and payload.end < today():
        raise HTTPException(400, "La date de fin doit être future")

    subscriber.plan = payload.plan
    subscriber.end_date = payload.end
    if payload.action == "Cancel Subscription":
        subscriber.status = "Churned"
    elif payload.action == "Renew":
        subscriber.status = "Active"
    add_history(db, subscriber, payload.action)
    db.commit()
    return subscriber_to_dict(load_subscriber(db, subscriber.id))


@router.get("/{subscriber_id}/status")
def subscriber_status(subscriber_id: int, db: Session = Depends(get_db)):
    subscriber = db.get(Subscriber, subscriber_id)
    if not subscriber:
        raise HTTPException(404, "Abonné introuvable")
    return {"id": subscriber.id, "status": display_status(subscriber), "end": subscriber.end_date}
