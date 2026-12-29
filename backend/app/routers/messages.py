from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.ai import auto_reply, generate_reply
from app.database import get_db
from app.models import AIInteraction, Conversation, Message, Subscriber
from app.schemas import ConversationUpdate, MessageCreate
from app.services import display_status, load_subscriber, message_to_dict
from app.whatsapp import deliver, engine_status, get_conversation, remember

router = APIRouter(prefix="/api", tags=["WhatsApp"])


def find_or_404(db: Session, subscriber_id: int) -> Subscriber:
    subscriber = db.get(Subscriber, subscriber_id)
    if not subscriber:
        raise HTTPException(404, "Abonné introuvable")
    return subscriber


def conversation_to_dict(db: Session, conversation: Conversation) -> dict:
    interactions = db.scalars(
        select(AIInteraction)
        .where(AIInteraction.conversation_id == conversation.id)
        .order_by(AIInteraction.id.desc())
        .limit(5)
    ).all()
    return {
        "subscriber_id": conversation.subscriber_id,
        "summary": conversation.summary,
        "intent": conversation.intent,
        "language": conversation.language,
        "context": conversation.context,
        "auto_reply": conversation.auto_reply,
        "opted_out": conversation.opted_out,
        "handoff": (conversation.context or {}).get("handoff"),
        "last_message_at": conversation.last_message_at,
        "ai_interactions": [
            {"id": item.id, "provider": item.provider, "response": item.response, "status": item.status, "created_at": item.created_at}
            for item in interactions
        ],
    }


@router.get("/conversations")
def list_conversations(q: str = "", db: Session = Depends(get_db)):
    subscribers = db.scalars(
        select(Subscriber).options(selectinload(Subscriber.messages)).order_by(Subscriber.id)
    ).all()
    result = []
    for subscriber in subscribers:
        if q and q.lower() not in subscriber.name.lower():
            continue
        messages = sorted(
            (item for item in subscriber.messages if item.status not in {"queued", "cancelled"}),
            key=lambda item: (item.created_at, item.id),
        )
        last = messages[-1].text if messages else "No messages"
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
    return [message_to_dict(item) for item in messages]


@router.post("/subscribers/{subscriber_id}/messages", status_code=201)
def send_message(subscriber_id: int, payload: MessageCreate, db: Session = Depends(get_db)):
    subscriber = find_or_404(db, subscriber_id)
    text = payload.text.strip()
    if not text:
        raise HTTPException(400, "Le message est vide")
    if payload.sender not in {"admin", "client", "ai"}:
        raise HTTPException(400, "Expéditeur inconnu")

    if payload.sender == "client":
        # Simulation d'un message reçu pour tester le contexte et la réponse automatique.
        message = Message(subscriber_id=subscriber.id, sender="client", text=text, status="received")
        db.add(message)
        db.flush()
        remember(db, subscriber, message)
        auto_reply(db, subscriber, message)
        db.commit()
        return message_to_dict(message)

    if payload.live and not engine_status().get("isReady"):
        raise HTTPException(400, "WhatsApp n'est pas connecté. Scannez d'abord le QR code.")
    message = Message(subscriber_id=subscriber.id, sender=payload.sender, text=text, mode="live" if payload.live else "demo")
    db.add(message)
    db.flush()
    deliver(db, subscriber, message)
    db.commit()
    if message.status == "failed":
        raise HTTPException(502, message.error_message or "Échec de l'envoi WhatsApp")
    return message_to_dict(message)


@router.get("/subscribers/{subscriber_id}/context")
def get_context(subscriber_id: int, db: Session = Depends(get_db)):
    conversation = get_conversation(db, find_or_404(db, subscriber_id))
    db.commit()
    return conversation_to_dict(db, conversation)


@router.put("/subscribers/{subscriber_id}/context")
def update_context(subscriber_id: int, payload: ConversationUpdate, db: Session = Depends(get_db)):
    conversation = get_conversation(db, find_or_404(db, subscriber_id))
    data = payload.model_dump(exclude_none=True)
    data.pop("handoff", None)
    for key, value in data.items():
        setattr(conversation, key, value)
    if data.get("auto_reply") is True:
        context = dict(conversation.context or {})
        context.pop("handoff", None)
        conversation.context = context
    db.commit()
    return conversation_to_dict(db, conversation)


@router.post("/subscribers/{subscriber_id}/ai-reply")
def suggest_reply(subscriber_id: int, db: Session = Depends(get_db)):
    interaction = generate_reply(db, find_or_404(db, subscriber_id))
    db.commit()
    if interaction.status == "failed":
        raise HTTPException(502, interaction.error_message)
    return {"id": interaction.id, "provider": interaction.provider, "intent": interaction.intent, "text": interaction.response}
