from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import Message, Subscriber
from app.schemas import MessageCreate
from app.services import display_status, load_subscriber

router = APIRouter(prefix="/api", tags=["WhatsApp"])


@router.get("/conversations")
def list_conversations(q: str = "", db: Session = Depends(get_db)):
    subscribers = db.scalars(
        select(Subscriber).options(selectinload(Subscriber.messages)).order_by(Subscriber.id)
    ).all()
    result = []
    for subscriber in subscribers:
        if q and q.lower() not in subscriber.name.lower():
            continue
        last = subscriber.messages[-1].text if subscriber.messages else "No messages"
        result.append({
            "id": subscriber.id,
            "name": subscriber.name,
            "plan": subscriber.plan,
            "status": display_status(subscriber),
            "phone": subscriber.phone,
            "end": subscriber.end_date,
            "last_message": last,
        })
    return result


@router.get("/subscribers/{subscriber_id}/messages")
def list_messages(subscriber_id: int, db: Session = Depends(get_db)):
    subscriber = load_subscriber(db, subscriber_id)
    if not subscriber:
        raise HTTPException(404, "Abonné introuvable")
    messages = sorted(subscriber.messages, key=lambda item: (item.created_at, item.id))
    return [{"from": item.sender, "text": item.text} for item in messages]


@router.post("/subscribers/{subscriber_id}/messages", status_code=201)
def send_message(subscriber_id: int, payload: MessageCreate, db: Session = Depends(get_db)):
    subscriber = db.get(Subscriber, subscriber_id)
    if not subscriber:
        raise HTTPException(404, "Abonné introuvable")
    text = payload.text.strip()
    if not text:
        raise HTTPException(400, "Le message est vide")
    if payload.sender not in {"admin", "client"}:
        raise HTTPException(400, "Expéditeur inconnu")
    message = Message(subscriber_id=subscriber.id, sender=payload.sender, text=text)
    db.add(message)
    db.commit()
    return {"from": message.sender, "text": message.text}
