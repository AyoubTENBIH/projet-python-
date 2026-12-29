import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, File, Header, HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.ai import PROVIDERS, auto_reply, get_ai_settings, is_configured
from app.config import save_env_value, settings
from app.database import SessionLocal, get_db
from app.models import (
    Campaign, CampaignRecipient, ContactMessage, Conversation, Message, MessageTemplate, Subscriber, WhatsAppContact,
)
from app.schemas import (
    AISettingsUpdate, CampaignCreate, CampaignLaunch, ContactCreate, ConversationUpdate, MessageCreate,
    TemplateCreate, WebhookEvent,
)
from app.services import display_status
from app.whatsapp import (
    WhatsAppError, engine_call, engine_status, find_subscriber, normalize_phone, read_contact_rows, register_contact, remember,
    render_contact_message, render_message, save_contact, save_contact_message, start_worker, sync_recent_messages,
)

router = APIRouter(prefix="/api", tags=["WhatsApp"])

CATEGORIES = {"reminder", "promotion", "newsletter", "welcome", "survey", "other"}
STATUSES = {"Active", "Expiring", "Churned", "Reactivated"}


# --- Session WhatsApp -------------------------------------------------------

@router.get("/whatsapp/status")
def whatsapp_status():
    return engine_status()


@router.post("/whatsapp/connect")
def whatsapp_connect():
    try:
        return engine_call("POST", "/initialize", {})
    except WhatsAppError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.post("/whatsapp/disconnect")
def whatsapp_disconnect():
    try:
        return engine_call("DELETE", "/disconnect")
    except WhatsAppError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.post("/whatsapp/logout")
def whatsapp_logout():
    try:
        return engine_call("DELETE", "/logout")
    except WhatsAppError as exc:
        raise HTTPException(503, str(exc)) from exc


# --- Contacts ---------------------------------------------------------------

def contact_to_dict(contact: WhatsAppContact, last: str | None = None) -> dict:
    return {
        "id": contact.id,
        "name": contact.name,
        "phone": "+" + contact.phone if contact.phone else "",
        "account": contact.account,
        "subscriber_id": contact.subscriber_id,
        "summary": contact.summary,
        "intent": contact.intent,
        "auto_reply": contact.auto_reply,
        "last_message_at": contact.last_message_at,
        "last_message": last,
    }


@router.post("/whatsapp/contacts", status_code=201)
def create_contact(payload: ContactCreate, db: Session = Depends(get_db)):
    try:
        contact = register_contact(db, payload.name, payload.phone)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    db.commit()
    return contact_to_dict(contact)


@router.post("/whatsapp/contacts/import")
async def import_contacts(file: UploadFile = File(...), db: Session = Depends(get_db)):
    content = await file.read()
    if not content:
        raise HTTPException(400, "Le fichier est vide")
    try:
        rows = read_contact_rows(file.filename or "", content)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    added = skipped = 0
    for name, phone in rows:
        try:
            register_contact(db, name or phone, phone)
            added += 1
        except ValueError:
            skipped += 1
    db.commit()
    return {"added": added, "skipped": skipped}


@router.post("/whatsapp/contacts/subscribers")
def import_subscribers(db: Session = Depends(get_db)):
    added = 0
    for subscriber in db.scalars(select(Subscriber).order_by(Subscriber.id)).all():
        try:
            register_contact(db, subscriber.name, subscriber.phone)
            added += 1
        except ValueError:
            continue
    db.commit()
    return {"added": added}


@router.get("/whatsapp/contacts")
def list_contacts(db: Session = Depends(get_db)):
    contacts = db.scalars(
        select(WhatsAppContact).order_by(WhatsAppContact.last_message_at.desc().nulls_last(), WhatsAppContact.name)
    ).all()
    last_ids = select(func.max(ContactMessage.id)).group_by(ContactMessage.contact_id)
    last = {item.contact_id: item.text for item in db.scalars(select(ContactMessage).where(ContactMessage.id.in_(last_ids))).all()}
    return [contact_to_dict(contact, last.get(contact.id)) for contact in contacts]


def load_contact(db: Session, contact_id: int) -> WhatsAppContact:
    contact = db.get(WhatsAppContact, contact_id)
    if not contact:
        raise HTTPException(404, "Contact introuvable")
    return contact


@router.get("/whatsapp/contacts/{contact_id}/messages")
def contact_messages(contact_id: int, db: Session = Depends(get_db)):
    contact = load_contact(db, contact_id)
    messages = db.scalars(
        select(ContactMessage).where(ContactMessage.contact_id == contact.id).order_by(ContactMessage.created_at, ContactMessage.id)
    ).all()
    return [{"id": item.id, "from": item.sender, "text": item.text, "created_at": item.created_at} for item in messages]


@router.post("/whatsapp/contacts/{contact_id}/messages", status_code=201)
def send_contact_message(contact_id: int, payload: MessageCreate, db: Session = Depends(get_db)):
    contact = load_contact(db, contact_id)
    text = payload.text.strip()
    if not text:
        raise HTTPException(400, "Le message est vide")
    try:
        result = engine_call("POST", "/send", {"chatId": contact.whatsapp_id, "message": text})
    except WhatsAppError as exc:
        raise HTTPException(502, str(exc)) from exc
    save_contact_message(db, contact, result.get("messageId"), "admin", text, datetime.utcnow())
    db.commit()
    return {"from": "admin", "text": text}


@router.post("/whatsapp/contacts/{contact_id}/ai-reply")
def suggest_contact(contact_id: int, db: Session = Depends(get_db)):
    from app.ai import suggest_contact_reply

    contact = load_contact(db, contact_id)
    try:
        text = suggest_contact_reply(db, contact)
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc
    db.commit()
    return {"text": text}


@router.put("/whatsapp/contacts/{contact_id}")
def update_contact(contact_id: int, payload: ConversationUpdate, db: Session = Depends(get_db)):
    contact = load_contact(db, contact_id)
    if payload.summary is not None:
        contact.summary = payload.summary
    if payload.auto_reply is not None:
        contact.auto_reply = payload.auto_reply
    db.commit()
    return contact_to_dict(contact)


def reply_later(subscriber_id: int | None, message_id: int | None, contact_id: int | None = None, chat_id: str = "") -> None:
    with SessionLocal() as db:
        subscriber = db.get(Subscriber, subscriber_id) if subscriber_id else None
        contact = db.get(WhatsAppContact, contact_id) if contact_id else None
        since = None
        if contact and contact.last_message_at:
            since = contact.last_message_at - timedelta(minutes=2)
        sync_recent_messages(db, chat_id, subscriber, contact, since=since)
        message = db.get(Message, message_id) if message_id else None
        if subscriber and message:
            auto_reply(db, subscriber, message)
        db.commit()


@router.post("/whatsapp/webhook")
def whatsapp_webhook(
    payload: WebhookEvent,
    background: BackgroundTasks,
    x_engine_token: str = Header(default=""),
    db: Session = Depends(get_db),
):
    if not secrets.compare_digest(x_engine_token, settings.whatsapp_engine_token):
        raise HTTPException(401, "Jeton invalide")
    data = payload.data
    whatsapp_message_id = data.get("messageId")
    existing = db.scalar(select(Message).where(Message.whatsapp_message_id == whatsapp_message_id)) if whatsapp_message_id else None

    if payload.event == "message-received":
        if existing:
            return {"success": True, "ignored": "duplicate"}
        content = (data.get("content") or "").strip()
        if not content or not data.get("from"):
            return {"success": True, "ignored": "empty"}
        subscriber = find_subscriber(db, data["from"], data.get("phone", ""))
        if not subscriber:
            return {"success": True, "ignored": "not-subscriber"}
        contact = save_contact(db, data["from"], data.get("name", "") or subscriber.name, data.get("phone", "") or subscriber.phone)
        contact.subscriber_id = subscriber.id
        save_contact_message(db, contact, whatsapp_message_id, "client", content, datetime.utcnow())
        message = Message(
            subscriber_id=subscriber.id, sender="client", text=content,
            mode="live", status="received", whatsapp_message_id=whatsapp_message_id,
        )
        db.add(message)
        db.flush()
        conversation = remember(db, subscriber, message)
        conversation.whatsapp_id = data.get("from") or conversation.whatsapp_id
        if content.lower() in {"stop", "arrêt", "arret"}:
            conversation.opted_out = True
        db.commit()
        background.add_task(reply_later, subscriber.id, message.id, contact.id, data.get("from") or "")
        return {"success": True}

    if payload.event == "message-sent":
        content = (data.get("content") or "").strip()
        chat_id = data.get("to") or data.get("from") or ""
        if not content or not chat_id:
            return {"success": True, "ignored": "empty"}
        if whatsapp_message_id and (
            db.scalar(select(Message.id).where(Message.whatsapp_message_id == whatsapp_message_id))
            or db.scalar(select(ContactMessage.id).where(ContactMessage.whatsapp_message_id == whatsapp_message_id))
        ):
            return {"success": True, "ignored": "duplicate"}
        subscriber = find_subscriber(db, chat_id, data.get("phone", ""))
        phone = normalize_phone(data.get("phone", ""))
        contact = db.scalar(select(WhatsAppContact).where(WhatsAppContact.whatsapp_id == chat_id))
        if contact is None and phone:
            contact = db.scalar(select(WhatsAppContact).where(WhatsAppContact.phone == phone))
        if not subscriber and contact is None:
            return {"success": True, "ignored": "not-subscriber"}
        if contact is None:
            contact = save_contact(db, chat_id, data.get("name", "") or subscriber.name, data.get("phone", "") or subscriber.phone)
        pending = None
        if subscriber:
            pending = db.scalar(
                select(Message)
                .where(
                    Message.subscriber_id == subscriber.id,
                    Message.sender.in_(["admin", "ai"]),
                    Message.text == content,
                    Message.whatsapp_message_id.is_(None),
                )
                .order_by(Message.id.desc())
                .limit(1)
            )
        if pending:
            pending.whatsapp_message_id = whatsapp_message_id
            save_contact_message(db, contact, whatsapp_message_id, "admin", content, datetime.utcnow())
            db.commit()
            return {"success": True, "ignored": "already-sent"}
        save_contact_message(db, contact, whatsapp_message_id, "admin", content, datetime.utcnow())
        if subscriber:
            contact.subscriber_id = subscriber.id
            message = Message(
                subscriber_id=subscriber.id, sender="admin", text=content,
                mode="live", status="sent", whatsapp_message_id=whatsapp_message_id,
            )
            db.add(message)
            db.flush()
            conversation = remember(db, subscriber, message)
            conversation.whatsapp_id = chat_id
            conversation.auto_reply = False
            context = dict(conversation.context or {})
            context["handoff"] = "human"
            conversation.context = context
        else:
            contact.auto_reply = False
        db.commit()
        return {"success": True}

    if existing and payload.event == "message-delivered" and existing.status == "sent":
        existing.status = "delivered"
        existing.delivered_at = datetime.utcnow()
    elif existing and payload.event == "message-read" and existing.status in {"sent", "delivered"}:
        existing.status = "read"
        existing.delivered_at = existing.delivered_at or datetime.utcnow()
        existing.read_at = datetime.utcnow()
    db.commit()
    return {"success": True}


# --- Modèles de messages ----------------------------------------------------

def template_to_dict(item: MessageTemplate) -> dict:
    return {"id": item.id, "name": item.name, "category": item.category, "message": item.message, "usage_count": item.usage_count}


@router.get("/templates")
def list_templates(db: Session = Depends(get_db)):
    return [template_to_dict(item) for item in db.scalars(select(MessageTemplate).order_by(MessageTemplate.id)).all()]


@router.post("/templates", status_code=201)
def create_template(payload: TemplateCreate, db: Session = Depends(get_db)):
    if payload.category not in CATEGORIES:
        raise HTTPException(400, "Catégorie inconnue")
    item = MessageTemplate(name=payload.name.strip(), category=payload.category, message=payload.message.strip())
    db.add(item)
    db.commit()
    return template_to_dict(item)


@router.delete("/templates/{template_id}")
def delete_template(template_id: int, db: Session = Depends(get_db)):
    item = db.get(MessageTemplate, template_id)
    if not item:
        raise HTTPException(404, "Modèle introuvable")
    db.delete(item)
    db.commit()
    return {"deleted": template_id}


# --- Campagnes --------------------------------------------------------------

def campaign_to_dict(campaign: Campaign) -> dict:
    statuses = [message.status for message in campaign.messages]
    total = len(campaign.recipients)
    sent = sum(status in {"sent", "delivered", "read"} for status in statuses)
    failed = statuses.count("failed")
    done = len(statuses) - statuses.count("queued")
    return {
        "id": campaign.id,
        "name": campaign.name,
        "message": campaign.message,
        "type": campaign.type,
        "audience": campaign.audience,
        "mode": campaign.mode,
        "status": campaign.status,
        "total": total,
        "sent": sent,
        "delivered": sum(status in {"delivered", "read"} for status in statuses),
        "read": statuses.count("read"),
        "failed": failed,
        "progress": round(done / total * 100) if total else 0,
        "created_at": campaign.created_at,
        "started_at": campaign.started_at,
        "completed_at": campaign.completed_at,
    }


def load_campaign(db: Session, campaign_id: int) -> Campaign:
    campaign = db.scalar(
        select(Campaign)
        .options(
            selectinload(Campaign.recipients).selectinload(CampaignRecipient.subscriber),
            selectinload(Campaign.recipients).selectinload(CampaignRecipient.contact),
            selectinload(Campaign.messages),
        )
        .where(Campaign.id == campaign_id)
    )
    if not campaign:
        raise HTTPException(404, "Campagne introuvable")
    return campaign


@router.get("/campaigns")
def list_campaigns(db: Session = Depends(get_db)):
    campaigns = db.scalars(
        select(Campaign)
        .options(selectinload(Campaign.recipients), selectinload(Campaign.messages))
        .order_by(Campaign.id.desc())
    ).all()
    return [campaign_to_dict(item) for item in campaigns]


@router.post("/campaigns", status_code=201)
def create_campaign(payload: CampaignCreate, db: Session = Depends(get_db)):
    if payload.type not in CATEGORIES:
        raise HTTPException(400, "Type de campagne inconnu")
    if payload.status and payload.status not in STATUSES:
        raise HTTPException(400, "Statut d'abonné inconnu")
    if not payload.message.strip():
        raise HTTPException(400, "Le message est vide")

    chosen = set(payload.contact_ids)
    contacts = [
        item for item in db.scalars(select(WhatsAppContact).order_by(WhatsAppContact.name)).all()
        if not chosen or item.id in chosen
    ]
    if not contacts:
        raise HTTPException(400, "Ajoutez d'abord des contacts WhatsApp")

    template = db.get(MessageTemplate, payload.template_id) if payload.template_id else None
    if template:
        template.usage_count += 1
    campaign = Campaign(
        name=payload.name.strip(),
        message=payload.message.strip(),
        type=payload.type,
        audience="Sélection" if chosen else "Contacts WhatsApp",
        template_id=template.id if template else None,
        recipients=[CampaignRecipient(contact_id=item.id, subscriber_id=item.subscriber_id) for item in contacts],
    )
    db.add(campaign)
    db.commit()
    return campaign_to_dict(load_campaign(db, campaign.id))


@router.get("/campaigns/{campaign_id}")
def get_campaign(campaign_id: int, db: Session = Depends(get_db)):
    campaign = load_campaign(db, campaign_id)
    by_contact = {message.contact_id: message for message in campaign.messages}
    result = campaign_to_dict(campaign)
    result["recipients"] = []
    for recipient in campaign.recipients:
        contact = recipient.contact
        message = by_contact.get(recipient.contact_id)
        result["recipients"].append({
            "contact_id": recipient.contact_id,
            "subscriber_id": recipient.subscriber_id,
            "name": contact.name if contact else "Contact supprimé",
            "phone": ("+" + contact.phone) if contact and contact.phone else "",
            "status": message.status if message else "pending",
            "error": message.error_message if message else None,
        })
    return result


def require_live() -> None:
    if not engine_status().get("isReady"):
        raise HTTPException(400, "WhatsApp n'est pas connecté. Scannez d'abord le QR code.")


@router.post("/campaigns/{campaign_id}/launch")
def launch_campaign(campaign_id: int, payload: CampaignLaunch, db: Session = Depends(get_db)):
    campaign = load_campaign(db, campaign_id)
    if campaign.status != "draft":
        raise HTTPException(400, "Cette campagne ne peut pas être lancée")
    if payload.live:
        require_live()
    campaign.mode = "live" if payload.live else "demo"
    for recipient in campaign.recipients:
        contact = recipient.contact
        if not contact:
            continue
        db.add(Message(
            subscriber_id=contact.subscriber_id,
            contact_id=contact.id,
            campaign_id=campaign.id,
            sender="admin",
            text=render_contact_message(db, campaign.message, contact),
            mode=campaign.mode,
            status="queued",
        ))
    campaign.status = "active"
    campaign.started_at = datetime.utcnow()
    db.commit()
    start_worker()
    return campaign_to_dict(load_campaign(db, campaign_id))


@router.post("/campaigns/{campaign_id}/pause")
def pause_campaign(campaign_id: int, db: Session = Depends(get_db)):
    campaign = load_campaign(db, campaign_id)
    if campaign.status != "active":
        raise HTTPException(400, "Seule une campagne en cours peut être mise en pause")
    campaign.status = "paused"
    db.commit()
    return campaign_to_dict(campaign)


@router.post("/campaigns/{campaign_id}/resume")
def resume_campaign(campaign_id: int, db: Session = Depends(get_db)):
    campaign = load_campaign(db, campaign_id)
    if campaign.status != "paused":
        raise HTTPException(400, "Cette campagne n'est pas en pause")
    if campaign.mode == "live":
        require_live()
    campaign.status = "active"
    db.commit()
    start_worker()
    return campaign_to_dict(campaign)


@router.post("/campaigns/{campaign_id}/cancel")
def cancel_campaign(campaign_id: int, db: Session = Depends(get_db)):
    campaign = load_campaign(db, campaign_id)
    if campaign.status not in {"draft", "active", "paused"}:
        raise HTTPException(400, "Cette campagne ne peut pas être annulée")
    for message in campaign.messages:
        if message.status == "queued":
            message.status = "cancelled"
    campaign.status = "cancelled"
    campaign.completed_at = datetime.utcnow()
    db.commit()
    return campaign_to_dict(campaign)


@router.delete("/campaigns/{campaign_id}")
def delete_campaign(campaign_id: int, db: Session = Depends(get_db)):
    campaign = load_campaign(db, campaign_id)
    if campaign.status == "active":
        raise HTTPException(400, "Mettez la campagne en pause avant de la supprimer")
    for message in campaign.messages:
        if message.status in {"queued", "cancelled"}:
            db.delete(message)
    db.delete(campaign)
    db.commit()
    return {"deleted": campaign_id}


# --- Réglages IA ------------------------------------------------------------

def ai_settings_to_dict(config) -> dict:
    return {
        "provider": config.provider,
        "model": config.model,
        "system_prompt": config.system_prompt,
        "context_window": config.context_window,
        "auto_reply": config.auto_reply,
        "configured": is_configured(config),
        "has_api_key": bool(settings.ai_api_key),
        "api_base_url": settings.ai_base_url,
        "providers": [{"id": key, "label": value["label"], "model": value["model"]} for key, value in PROVIDERS.items()],
    }


@router.get("/ai/settings")
def read_ai_settings(db: Session = Depends(get_db)):
    config = get_ai_settings(db)
    db.commit()
    return ai_settings_to_dict(config)


@router.put("/ai/settings")
def update_ai_settings(payload: AISettingsUpdate, db: Session = Depends(get_db)):
    if payload.provider not in PROVIDERS:
        raise HTTPException(400, "Fournisseur IA inconnu")
    config = get_ai_settings(db)
    config.provider = payload.provider
    config.model = payload.model.strip()
    config.system_prompt = payload.system_prompt.strip() or config.system_prompt
    config.context_window = payload.context_window
    config.auto_reply = payload.auto_reply
    if payload.api_key is not None and payload.api_key.strip():
        key = payload.api_key.strip()
        save_env_value("AI_API_KEY", key)
        settings.ai_api_key = key
    if payload.api_base_url is not None:
        base_url = payload.api_base_url.strip()
        save_env_value("AI_BASE_URL", base_url)
        settings.ai_base_url = base_url
    db.commit()
    return ai_settings_to_dict(config)
