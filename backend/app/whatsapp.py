"""Liaison avec le moteur WhatsApp et envoi des campagnes."""

import csv
import io
import json
import re
import threading
import time
from datetime import datetime, timedelta
from urllib import error, request

from openpyxl import load_workbook

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.models import Campaign, ContactMessage, Conversation, Message, Plan, Subscriber, WhatsAppContact
from app.services import display_status

INTENTS = {
    "cancellation": ("résilier", "resilier", "annuler", "arrêter", "arreter", "désabonner"),
    "renewal": ("renouvel", "prolonger", "expire"),
    "payment": ("payer", "paiement", "facture", "prix", "tarif", "combien"),
    "upgrade": ("changer de formule", "passer à", "passer en", "upgrade"),
    "support": ("problème", "probleme", "erreur", "bug", "aide", "accès", "acces"),
}

_worker_lock = threading.Lock()
_worker: threading.Thread | None = None


class WhatsAppError(Exception):
    pass


def normalize_phone(phone: str) -> str:
    """+212 6 61 24 18 07 ou 0661241807 -> 212661241807"""
    digits = re.sub(r"\D", "", phone or "")
    if digits.startswith("00"):
        digits = digits[2:]
    if len(digits) == 10 and digits.startswith("0"):
        digits = "212" + digits[1:]
    elif len(digits) == 9 and digits[0] in "567":
        digits = "212" + digits
    return digits


def engine_call(method: str, path: str, body: dict | None = None, timeout: float = 30) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = request.Request(
        settings.whatsapp_engine_url + "/whatsapp" + path,
        data=data,
        method=method,
        headers={"Content-Type": "application/json", "X-Engine-Token": settings.whatsapp_engine_token},
    )
    try:
        with request.urlopen(req, timeout=timeout) as response:
            return json.loads(response.read())
    except error.HTTPError as exc:
        try:
            detail = json.loads(exc.read()).get("error", str(exc))
        except ValueError:
            detail = str(exc)
        raise WhatsAppError(detail) from exc
    except (error.URLError, TimeoutError, OSError) as exc:
        raise WhatsAppError("Le moteur WhatsApp n'est pas démarré (backend/whatsapp-engine).") from exc


def engine_status() -> dict:
    try:
        return engine_call("GET", "/status", timeout=2)
    except WhatsAppError as exc:
        return {"state": "offline", "isReady": False, "error": str(exc)}


def render_message(db: Session, text: str, subscriber: Subscriber) -> str:
    plan = db.get(Plan, subscriber.plan)
    values = {
        "nom": subscriber.name,
        "prenom": subscriber.name.split(" ")[0],
        "formule": subscriber.plan,
        "expiration": subscriber.end_date.strftime("%d/%m/%Y"),
        "prix": f"{plan.price:.0f} DH" if plan else "",
    }
    for key, value in values.items():
        text = text.replace("{" + key + "}", value)
    return text


def render_contact_message(db: Session, text: str, contact: WhatsAppContact) -> str:
    if contact.subscriber_id:
        subscriber = db.get(Subscriber, contact.subscriber_id)
        if subscriber:
            return render_message(db, text, subscriber)
    name = contact.name or contact.phone or ""
    values = {"nom": name, "prenom": name.split(" ")[0], "formule": "", "expiration": "", "prix": ""}
    for key, value in values.items():
        text = text.replace("{" + key + "}", value)
    return text


def detect_intent(text: str) -> str:
    lowered = text.lower()
    for intent, words in INTENTS.items():
        if any(word in lowered for word in words):
            return intent
    return "question" if "?" in text else "other"


def get_conversation(db: Session, subscriber: Subscriber) -> Conversation:
    conversation = db.scalar(select(Conversation).where(Conversation.subscriber_id == subscriber.id))
    if conversation is None:
        conversation = Conversation(subscriber_id=subscriber.id, context={})
        db.add(conversation)
        db.flush()
    return conversation


def remember(db: Session, subscriber: Subscriber, message: Message) -> Conversation:
    """Met à jour le contexte enregistré de la conversation."""
    conversation = get_conversation(db, subscriber)
    context = dict(conversation.context or {})
    context.update({
        "plan": subscriber.plan,
        "status": display_status(subscriber),
        "end": subscriber.end_date.isoformat(),
        "last_sender": message.sender,
    })
    if message.sender == "client":
        conversation.intent = detect_intent(message.text)
        context["last_client_message"] = message.text
    if message.campaign_id:
        context["last_campaign_id"] = message.campaign_id
    conversation.context = context
    conversation.last_message_at = message.created_at or datetime.utcnow()
    refresh_summary(db, subscriber, conversation)
    return conversation


def refresh_summary(db: Session, subscriber: Subscriber, conversation: Conversation, limit: int = 10) -> None:
    """Construit le contexte à partir des derniers messages, sans saisie manuelle."""
    recent = db.scalars(
        select(Message)
        .where(Message.subscriber_id == subscriber.id, Message.status.not_in(["queued", "failed", "cancelled"]))
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(limit)
    ).all()
    lines = []
    for item in reversed(recent):
        who = "Client" if item.sender == "client" else "SmartAbo"
        lines.append(f"{who}: {item.text[:180]}")
    conversation.summary = "\n".join(lines)


def sync_recent_messages(
    db: Session,
    chat_id: str,
    subscriber: Subscriber | None,
    contact: WhatsAppContact | None,
    limit: int = 10,
    since: datetime | None = None,
) -> None:
    """Enregistre les derniers messages WhatsApp déjà présents dans la conversation."""
    if not chat_id or not engine_status().get("isReady"):
        return
    try:
        data = engine_call("POST", "/messages", {"chatId": chat_id, "limit": limit}, timeout=40)
    except WhatsAppError:
        return
    for item in data.get("messages") or []:
        text = (item.get("text") or "").strip()
        message_id = item.get("id")
        if not text or not message_id:
            continue
        created = datetime.utcfromtimestamp(item["timestamp"]) if item.get("timestamp") else datetime.utcnow()
        if since and created < since:
            continue
        sender = "admin" if item.get("fromMe") else "client"
        if contact:
            save_contact_message(db, contact, message_id, sender, text, created)
        if subscriber and not db.scalar(select(Message.id).where(Message.whatsapp_message_id == message_id)):
            message = Message(
                subscriber_id=subscriber.id,
                sender=sender,
                text=text,
                mode="live",
                status="sent" if sender == "admin" else "received",
                whatsapp_message_id=message_id,
                created_at=created,
            )
            db.add(message)
            db.flush()
            remember(db, subscriber, message)


def deliver_contact(db: Session, contact: WhatsAppContact, message: Message) -> Message:
    """Envoie un message de campagne à un contact WhatsApp."""
    if message.mode == "live":
        try:
            result = engine_call("POST", "/send", {"chatId": contact.whatsapp_id, "message": message.text})
        except WhatsAppError as exc:
            message.status = "failed"
            message.error_message = str(exc)
            return message
        message.whatsapp_message_id = result.get("messageId")
        if result.get("chatId"):
            contact.whatsapp_id = result["chatId"]
        save_contact_message(db, contact, message.whatsapp_message_id, "admin", message.text, datetime.utcnow())
    message.status = "sent"
    message.sent_at = datetime.utcnow()
    message.error_message = None
    return message


def deliver(db: Session, subscriber: Subscriber, message: Message) -> Message:
    """Envoie réellement un message en mode live, ou le marque envoyé en démo."""
    if message.mode == "live":
        conversation = get_conversation(db, subscriber)
        chat_id = conversation.whatsapp_id or f"{normalize_phone(subscriber.phone)}@c.us"
        try:
            result = engine_call("POST", "/send", {"chatId": chat_id, "message": message.text})
        except WhatsAppError as exc:
            message.status = "failed"
            message.error_message = str(exc)
            return message
        message.whatsapp_message_id = result.get("messageId")
        conversation.whatsapp_id = result.get("chatId") or chat_id
        contact = db.scalar(select(WhatsAppContact).where(WhatsAppContact.subscriber_id == subscriber.id))
        if contact:
            save_contact_message(db, contact, message.whatsapp_message_id, "admin", message.text, datetime.utcnow())
    message.status = "sent"
    message.sent_at = datetime.utcnow()
    message.error_message = None
    remember(db, subscriber, message)
    return message


def find_subscriber(db: Session, whatsapp_id: str, phone: str) -> Subscriber | None:
    conversation = db.scalar(select(Conversation).where(Conversation.whatsapp_id == whatsapp_id))
    if conversation:
        return conversation.subscriber
    wanted = normalize_phone(phone)
    for subscriber in db.scalars(select(Subscriber)).all():
        if wanted and normalize_phone(subscriber.phone) == wanted:
            return subscriber
    return None


def save_contact(db: Session, whatsapp_id: str, name: str = "", phone: str = "", account: str | None = None) -> WhatsAppContact:
    """Crée ou met à jour un contact WhatsApp dans PostgreSQL."""
    phone = normalize_phone(phone)
    contact = db.scalar(select(WhatsAppContact).where(WhatsAppContact.whatsapp_id == whatsapp_id))
    if contact is None and phone:
        contact = db.scalar(select(WhatsAppContact).where(WhatsAppContact.phone == phone))
    if contact is None:
        contact = WhatsAppContact(whatsapp_id=whatsapp_id, name="", phone=phone)
        db.add(contact)
    if name:
        contact.name = name[:160]
    if phone:
        contact.phone = phone
    if account:
        contact.account = account
    if not contact.name:
        contact.name = "+" + phone if phone else whatsapp_id.split("@")[0]
    db.flush()
    return contact


def save_contact_message(db: Session, contact: WhatsAppContact, message_id: str | None, sender: str, text: str, created_at: datetime) -> bool:
    if message_id and db.scalar(select(ContactMessage.id).where(ContactMessage.whatsapp_message_id == message_id)):
        return False
    try:
        with db.begin_nested():
            db.add(ContactMessage(contact_id=contact.id, whatsapp_message_id=message_id, sender=sender, text=text, created_at=created_at))
            db.flush()
    except IntegrityError:
        return False
    if contact.last_message_at is None or created_at >= contact.last_message_at:
        contact.last_message_at = created_at
        if sender == "client":
            contact.intent = detect_intent(text)
    refresh_contact_summary(db, contact)
    db.flush()
    return True


def refresh_contact_summary(db: Session, contact: WhatsAppContact, limit: int = 10) -> None:
    recent = db.scalars(
        select(ContactMessage)
        .where(ContactMessage.contact_id == contact.id)
        .order_by(ContactMessage.created_at.desc(), ContactMessage.id.desc())
        .limit(limit)
    ).all()
    lines = []
    for item in reversed(recent):
        who = "Client" if item.sender == "client" else "SmartAbo"
        lines.append(f"{who}: {item.text[:180]}")
    contact.summary = "\n".join(lines)


def register_contact(db: Session, name: str, phone: str) -> WhatsAppContact:
    """Enregistre un contact. Les messages ne commencent qu'à partir de la connexion."""
    phone = normalize_phone(phone)
    if len(phone) < 9:
        raise ValueError("Numéro de téléphone invalide")
    existing = db.scalar(select(WhatsAppContact).where(WhatsAppContact.phone == phone))
    contact = save_contact(db, existing.whatsapp_id if existing else f"{phone}@c.us", name.strip(), phone)
    subscriber = find_subscriber(db, contact.whatsapp_id, phone)
    if subscriber:
        contact.subscriber_id = subscriber.id
        get_conversation(db, subscriber).whatsapp_id = contact.whatsapp_id
    return contact


def _header(value) -> str:
    return re.sub(r"[^a-z]", "", str(value or "").strip().lower())


def read_contact_rows(filename: str, content: bytes) -> list[tuple[str, str]]:
    """Lit un fichier CSV ou Excel avec les colonnes nom et téléphone."""
    name = filename.lower()
    if name.endswith(".csv"):
        text = content.decode("utf-8-sig", errors="replace")
        try:
            dialect = csv.Sniffer().sniff(text[:2048], delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        rows = list(csv.reader(io.StringIO(text), dialect))
    elif name.endswith((".xlsx", ".xlsm")):
        sheet = load_workbook(io.BytesIO(content), read_only=True, data_only=True).active
        rows = [[cell for cell in row] for row in sheet.iter_rows(values_only=True)]
    else:
        raise ValueError("Utilisez un fichier CSV ou Excel (.xlsx)")

    rows = [row for row in rows if any(str(cell or "").strip() for cell in row)]
    if not rows:
        return []
    headers = [_header(cell) for cell in rows[0]]
    name_keys = {"nom", "name", "contact", "prenom"}
    phone_keys = {"telephone", "phone", "tel", "numero", "mobile", "whatsapp"}
    name_at = next((i for i, key in enumerate(headers) if key in name_keys), None)
    phone_at = next((i for i, key in enumerate(headers) if key in phone_keys), None)
    start = 1 if name_at is not None or phone_at is not None else 0
    if phone_at is None:
        phone_at = 1 if len(rows[0]) > 1 else 0
        name_at = 0 if phone_at else None
    if name_at is None:
        name_at = 0 if phone_at != 0 else (1 if len(rows[0]) > 1 else 0)

    contacts = []
    for row in rows[start:]:
        values = ["" if cell is None else str(cell).strip() for cell in row]
        contacts.append((
            values[name_at] if name_at < len(values) else "",
            values[phone_at] if phone_at < len(values) else "",
        ))
    return contacts


def _hourly_limit_reached(db: Session) -> bool:
    since = datetime.utcnow() - timedelta(hours=1)
    sent = db.scalar(
        select(func.count(Message.id)).where(
            Message.mode == "live", Message.campaign_id.is_not(None), Message.sent_at >= since
        )
    )
    return sent >= settings.whatsapp_max_per_hour


def _process_next() -> float | None:
    """Traite un message en attente. Renvoie le délai avant le suivant, ou None si fini."""
    with SessionLocal() as db:
        campaign = db.scalar(select(Campaign).where(Campaign.status == "active").order_by(Campaign.id).limit(1))
        if campaign is None:
            return None
        message = db.scalar(
            select(Message)
            .where(Message.campaign_id == campaign.id, Message.status == "queued")
            .order_by(Message.id)
            .limit(1)
        )
        if message is None:
            campaign.status = "completed"
            campaign.completed_at = datetime.utcnow()
            db.commit()
            return 0

        if message.mode == "live":
            if not engine_status().get("isReady") or _hourly_limit_reached(db):
                campaign.status = "paused"
                db.commit()
                return 0

        contact = db.get(WhatsAppContact, message.contact_id) if message.contact_id else None
        if contact:
            deliver_contact(db, contact, message)
        else:
            subscriber = db.get(Subscriber, message.subscriber_id)
            if subscriber and get_conversation(db, subscriber).opted_out:
                message.status = "cancelled"
                message.error_message = "Abonné désinscrit des messages"
            elif subscriber:
                deliver(db, subscriber, message)
            else:
                message.status = "failed"
                message.error_message = "Destinataire introuvable"
        db.commit()
        return settings.whatsapp_delay_seconds if message.mode == "live" else 0


def pause_active_campaigns() -> None:
    with SessionLocal() as db:
        for campaign in db.scalars(select(Campaign).where(Campaign.status == "active")).all():
            campaign.status = "paused"
        db.commit()


def _run_worker() -> None:
    global _worker
    while True:
        try:
            delay = _process_next()
        except Exception as exc:  # évite de perdre le worker silencieusement
            print("Erreur campagne WhatsApp :", exc)
            pause_active_campaigns()
            delay = None
        if delay is None:
            with _worker_lock:
                with SessionLocal() as db:
                    pending = db.scalar(select(Campaign.id).where(Campaign.status == "active").limit(1))
                if pending is None:
                    _worker = None
                    return
            delay = 1
        time.sleep(delay)


def start_worker() -> None:
    global _worker
    with _worker_lock:
        if _worker is None:
            _worker = threading.Thread(target=_run_worker, daemon=True)
            _worker.start()


_inbox_started = False


def answer_waiting_contacts() -> None:
    """Récupère une réponse client manquée, puis laisse l'IA répondre si c'est encore prévu."""
    from app.ai import auto_reply

    if not engine_status().get("isReady"):
        return
    with SessionLocal() as db:
        contacts = db.scalars(select(WhatsAppContact).where(WhatsAppContact.subscriber_id.is_not(None))).all()
        for contact in contacts:
            subscriber = db.get(Subscriber, contact.subscriber_id)
            if not subscriber:
                continue
            conversation = get_conversation(db, subscriber)
            if not conversation.auto_reply:
                continue
            since = (contact.last_message_at - timedelta(minutes=2)) if contact.last_message_at else None
            sync_recent_messages(db, contact.whatsapp_id, subscriber, contact, since=since)
            db.flush()
            source = db.scalar(
                select(Message)
                .where(Message.subscriber_id == subscriber.id, Message.sender == "client")
                .order_by(Message.created_at.desc(), Message.id.desc())
                .limit(1)
            )
            last = db.scalar(
                select(Message)
                .where(Message.subscriber_id == subscriber.id, Message.status.not_in(["queued", "failed", "cancelled"]))
                .order_by(Message.created_at.desc(), Message.id.desc())
                .limit(1)
            )
            if source and last and last.sender == "client":
                auto_reply(db, subscriber, source)
        db.commit()


def _watch_inbox() -> None:
    while True:
        try:
            answer_waiting_contacts()
        except Exception as exc:
            print("Erreur réception WhatsApp :", exc)
        time.sleep(15)


def start_inbox_watch() -> None:
    global _inbox_started
    if _inbox_started:
        return
    _inbox_started = True
    threading.Thread(target=_watch_inbox, daemon=True).start()
