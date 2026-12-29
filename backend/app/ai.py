"""Assistant IA des conversations WhatsApp.

Groq, OpenRouter et Ollama utilisent le format OpenAI /chat/completions.
Gemini utilise l'API native, car les nouvelles clés AI Studio commencent par AQ.
Pour brancher une API gratuite : choisir le fournisseur dans l'interface
et renseigner AI_API_KEY dans backend/.env.
"""

import json
from datetime import datetime
from urllib import error, request

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.models import AIInteraction, AISettings, ContactMessage, Conversation, Invoice, Message, Plan, Subscriber, WhatsAppContact
from app.services import display_status, invoice_balance, metrics, upcoming_expirations
from app.whatsapp import WhatsAppError, deliver, engine_call, get_conversation, save_contact_message

PROVIDERS = {
    "demo": {"label": "Démo locale", "url": "", "model": ""},
    "gemini": {"label": "Google Gemini", "url": "https://generativelanguage.googleapis.com/v1beta", "model": "gemini-3.5-flash-lite"},
    "groq": {"label": "Groq", "url": "https://api.groq.com/openai/v1", "model": "openai/gpt-oss-20b"},
    "openrouter": {"label": "OpenRouter", "url": "https://openrouter.ai/api/v1", "model": "openrouter/free"},
    "ollama": {"label": "Ollama (local)", "url": "http://127.0.0.1:11434/v1", "model": "llama3.2"},
}

DEFAULT_PROMPT = (
    "Tu es l'assistant WhatsApp de SmartAbo, une plateforme de formation en ligne au Maroc. "
    "Réponds en français, poliment, en 2 ou 3 phrases. Utilise uniquement la fiche client et les derniers messages. "
    "Si le client répond à une offre ou une campagne, confirme son intérêt, rappelle la formule et le prix s'ils sont connus, "
    "puis indique qu'un conseiller va continuer. N'invente aucun paiement, aucune réduction et aucune date. "
    "Si la demande est précise, un paiement ou une réclamation, réponds brièvement et laisse la suite à un conseiller."
)


def get_ai_settings(db: Session) -> AISettings:
    config = db.scalar(select(AISettings).order_by(AISettings.id).limit(1))
    if config is None:
        config = AISettings(provider="demo", system_prompt=DEFAULT_PROMPT)
        db.add(config)
        db.flush()
    return config


def is_configured(config: AISettings) -> bool:
    if config.provider == "demo":
        return False
    return config.provider == "ollama" or bool(settings.ai_api_key)


def build_prompt(db: Session, subscriber: Subscriber, conversation: Conversation, config: AISettings) -> list[dict]:
    """Assemble le contexte envoyé à l'IA : consignes, profil, résumé et derniers messages."""
    plans = ", ".join(f"{plan.name} {plan.price:.0f} DH/mois ({plan.description})" for plan in db.scalars(select(Plan)).all())
    due = sum(invoice_balance(invoice) for invoice in subscriber.invoices)
    profile = (
        f"Abonné : {subscriber.name}\n"
        f"Formule : {subscriber.plan} — statut {display_status(subscriber)}\n"
        f"Expiration : {subscriber.end_date.strftime('%d/%m/%Y')}\n"
        f"Reste à payer : {due:.0f} DH\n"
        f"Formules disponibles : {plans}\n"
        f"Intention détectée : {conversation.intent or 'inconnue'}\n"
        f"Résumé de la conversation : {conversation.summary or 'aucun'}"
    )
    recent = db.scalars(
        select(Message)
        .where(Message.subscriber_id == subscriber.id, Message.status.not_in(["queued", "failed", "cancelled"]))
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(config.context_window)
    ).all()
    history = [
        {"role": "user" if item.sender == "client" else "assistant", "content": item.text}
        for item in reversed(recent)
    ]
    return [{"role": "system", "content": f"{config.system_prompt or DEFAULT_PROMPT}\n\n{profile}"}, *history]


def demo_reply(subscriber: Subscriber, conversation: Conversation) -> str:
    first = subscriber.name.split(" ")[0]
    end = subscriber.end_date.strftime("%d/%m/%Y")
    replies = {
        "renewal": f"Bonjour {first}, votre abonnement {subscriber.plan} expire le {end}. Je peux vous aider à le renouveler dès maintenant.",
        "payment": f"Bonjour {first}, je vérifie votre paiement pour la formule {subscriber.plan} et je reviens vers vous.",
        "cancellation": f"Bonjour {first}, merci pour votre message. Pouvez-vous me dire ce qui vous pousse à arrêter ? Nous pouvons peut-être adapter votre formule.",
        "upgrade": f"Bonjour {first}, je peux vous présenter les avantages des autres formules et organiser le changement.",
        "support": f"Bonjour {first}, désolé pour la gêne. Pouvez-vous me décrire le problème rencontré ?",
    }
    return replies.get(conversation.intent, f"Bonjour {first}, votre abonnement {subscriber.plan} expire le {end}. Comment puis-je vous aider ?")


def call_gemini(config: AISettings, prompt: list[dict], max_tokens: int = 300) -> str:
    """Appelle Gemini avec une clé AI Studio, y compris les clés AQ."""
    model = config.model or PROVIDERS["gemini"]["model"]
    system = next((item["content"] for item in prompt if item["role"] == "system"), DEFAULT_PROMPT)
    contents = []
    for item in prompt:
        if item["role"] == "system" or not item.get("content"):
            continue
        role = "user" if item["role"] == "user" else "model"
        if contents and contents[-1]["role"] == role:
            contents[-1]["parts"][0]["text"] += "\n" + item["content"]
        else:
            contents.append({"role": role, "parts": [{"text": item["content"]}]})
    if contents and contents[0]["role"] == "model":
        contents.insert(0, {"role": "user", "parts": [{"text": "Voici le début de la conversation."}]})
    # Gemini refuse une requête qui se termine par un message de l'assistant.
    if not contents or contents[-1]["role"] == "model":
        contents.append({"role": "user", "parts": [{"text": "Réponds au client en tenant compte des derniers messages."}]})
    base_url = (settings.ai_base_url or PROVIDERS["gemini"]["url"]).rstrip("/")
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.4, "maxOutputTokens": max_tokens},
    }
    req = request.Request(
        f"{base_url}/models/{model}:generateContent",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": settings.ai_api_key},
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=30) as response:
            data = json.loads(response.read())
        parts = data["candidates"][0]["content"]["parts"]
        text = "".join(part.get("text", "") for part in parts).strip()
        if not text:
            raise RuntimeError("Réponse IA vide")
        return text
    except error.HTTPError as exc:
        raise RuntimeError(f"Erreur API IA ({exc.code})") from exc
    except (error.URLError, TimeoutError, OSError, KeyError, IndexError, ValueError, AttributeError) as exc:
        raise RuntimeError("Impossible d'obtenir une réponse de l'API IA") from exc


def call_provider(config: AISettings, prompt: list[dict], max_tokens: int = 300) -> str:
    if config.provider == "gemini" and not settings.ai_base_url:
        return call_gemini(config, prompt, max_tokens)
    provider = PROVIDERS[config.provider]
    base_url = (settings.ai_base_url or provider["url"]).rstrip("/")
    body = {"model": config.model or provider["model"], "messages": prompt, "temperature": 0.4, "max_tokens": max_tokens}
    headers = {"Content-Type": "application/json", "User-Agent": "sublytic"}
    if settings.ai_api_key:
        headers["Authorization"] = f"Bearer {settings.ai_api_key}"
    req = request.Request(base_url + "/chat/completions", data=json.dumps(body).encode(), headers=headers, method="POST")
    try:
        with request.urlopen(req, timeout=30) as response:
            data = json.loads(response.read())
        return data["choices"][0]["message"]["content"].strip()
    except error.HTTPError as exc:
        raise RuntimeError(f"Erreur API IA ({exc.code})") from exc
    except (error.URLError, TimeoutError, OSError, KeyError, IndexError, ValueError, AttributeError) as exc:
        raise RuntimeError("Impossible d'obtenir une réponse de l'API IA") from exc


def assistant_snapshot(db: Session) -> str:
    """Prépare les chiffres Sublytic envoyés à l'assistant IA."""
    subscribers = db.scalars(
        select(Subscriber).options(selectinload(Subscriber.invoices).selectinload(Invoice.payments))
    ).all()
    stats = metrics(subscribers)
    plans = ", ".join(f"{plan.name} {plan.price:.0f} DH/mois ({plan.description})" for plan in db.scalars(select(Plan)).all())
    by_plan = []
    for plan in db.scalars(select(Plan)).all():
        group = [item for item in subscribers if item.plan == plan.name]
        churned = sum(1 for item in group if display_status(item) == "Churned")
        by_plan.append(f"{plan.name}: {len(group)} abonnés, {churned} résiliés")
    expiring = upcoming_expirations(subscribers, 7)
    due = sum(invoice_balance(invoice) for item in subscribers for invoice in item.invoices)
    lines = [
        f"Abonnés : {stats['total']}",
        f"Actifs : {stats['active']}",
        f"Résiliés : {stats['churned']}",
        f"Rétention : {stats['retention']}%",
        f"Taux de résiliation : {stats['churn_rate']}%",
        f"Reste à payer : {due:.0f} DH",
        f"Formules : {plans}",
        "Répartition : " + " ; ".join(by_plan),
        "Expirent sous 7 jours : " + (", ".join(f"{item.name} ({item.plan}, {item.end_date.strftime('%d/%m/%Y')})" for item in expiring) or "aucun"),
        "Liste des abonnés :",
    ]
    for item in sorted(subscribers, key=lambda row: row.name):
        balance = sum(invoice_balance(invoice) for invoice in item.invoices)
        lines.append(
            f"- {item.name} | {item.plan} | {display_status(item)} | fin {item.end_date.strftime('%d/%m/%Y')} | reste {balance:.0f} DH"
        )
    return "\n".join(lines)


def ask_assistant(db: Session, question: str, history: list[dict] | None = None) -> str:
    """Répond à une question de l'assistant avec l'API IA et les données Sublytic."""
    config = get_ai_settings(db)
    if not is_configured(config):
        raise RuntimeError("Configurez d'abord l'API IA dans Settings.")
    prompt = [{
        "role": "system",
        "content": (
            "Tu es l'assistant de SmartAbo, une plateforme de formation en ligne au Maroc. "
            "Tu discutes avec l'administrateur. Réponds en français, clairement, comme dans un chat. "
            "Appuie-toi uniquement sur les données fournies. N'invente aucun chiffre, aucun abonné et aucun paiement. "
            "Si une information manque, dis-le. Réponds en texte simple, sans markdown.\n\n"
            f"Données actuelles :\n{assistant_snapshot(db)}"
        ),
    }]
    for item in history or []:
        if item.get("question"):
            prompt.append({"role": "user", "content": item["question"]})
        if item.get("answer"):
            prompt.append({"role": "assistant", "content": item["answer"]})
    prompt.append({"role": "user", "content": question})
    return call_provider(config, prompt, max_tokens=700)


def generate_reply(db: Session, subscriber: Subscriber, source: Message | None = None) -> AIInteraction:
    config = get_ai_settings(db)
    conversation = get_conversation(db, subscriber)
    prompt = build_prompt(db, subscriber, conversation, config)
    if source is None:
        source = db.scalar(
            select(Message)
            .where(Message.subscriber_id == subscriber.id, Message.sender == "client")
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(1)
        )

    use_api = is_configured(config)
    interaction = AIInteraction(
        conversation_id=conversation.id,
        source_message_id=source.id if source else None,
        provider=config.provider if use_api else "demo",
        model=(config.model or PROVIDERS[config.provider]["model"]) if use_api else "",
        intent=conversation.intent,
        prompt_context=prompt,
        status="suggested",
    )
    try:
        interaction.response = call_provider(config, prompt) if use_api else demo_reply(subscriber, conversation)
    except RuntimeError as exc:
        interaction.status = "failed"
        interaction.error_message = str(exc)
    db.add(interaction)
    db.flush()
    return interaction


def auto_reply(db: Session, subscriber: Subscriber, source: Message) -> None:
    """Répond automatiquement si l'option est activée et qu'une API IA est configurée."""
    config = get_ai_settings(db)
    conversation = get_conversation(db, subscriber)
    if not (config.auto_reply and conversation.auto_reply and not conversation.opted_out and is_configured(config)):
        return
    interaction = generate_reply(db, subscriber, source)
    if interaction.status == "failed" or not interaction.response:
        return
    reply = Message(subscriber_id=subscriber.id, sender="ai", text=interaction.response[:4096], mode=source.mode)
    db.add(reply)
    db.flush()
    deliver(db, subscriber, reply)
    interaction.reply_message_id = reply.id
    interaction.status = "sent" if reply.status == "sent" else "failed"
    interaction.error_message = reply.error_message
    if reply.status == "sent":
        # Une réponse courte, puis le conseiller reprend la conversation.
        conversation.auto_reply = False
        context = dict(conversation.context or {})
        context["handoff"] = "human"
        conversation.context = context


def handoff_to_human(conversation: Conversation) -> None:
    conversation.auto_reply = False
    context = dict(conversation.context or {})
    context["handoff"] = "human"
    conversation.context = context


def contact_prompt(db: Session, contact: WhatsAppContact, config: AISettings) -> list[dict]:
    recent = db.scalars(
        select(ContactMessage)
        .where(ContactMessage.contact_id == contact.id)
        .order_by(ContactMessage.created_at.desc(), ContactMessage.id.desc())
        .limit(config.context_window)
    ).all()
    history = [
        {"role": "user" if item.sender == "client" else "assistant", "content": item.text}
        for item in reversed(recent)
    ]
    plans = ", ".join(f"{plan.name} {plan.price:.0f} DH/mois ({plan.description})" for plan in db.scalars(select(Plan)).all())
    return [{
        "role": "system",
        "content": (
            f"{config.system_prompt or DEFAULT_PROMPT}\n\n"
            f"Contact : {contact.name or contact.phone or 'inconnu'}\n"
            f"Formules disponibles : {plans or 'non renseignées'}\n"
            f"Intention détectée : {contact.intent or 'inconnue'}\n"
            f"Derniers messages :\n{contact.summary or 'aucun'}"
        ),
    }, *history]


def suggest_contact_reply(db: Session, contact: WhatsAppContact) -> str:
    config = get_ai_settings(db)
    prompt = contact_prompt(db, contact, config)
    if is_configured(config):
        return call_provider(config, prompt)[:4096]
    first = (contact.name or "bonjour").split(" ")[0]
    return f"Bonjour {first}, merci pour votre message. Un conseiller SmartAbo va vous répondre."


def auto_reply_contact(db: Session, contact: WhatsAppContact) -> None:
    """Répond à un contact qui n'est pas encore relié à un abonné, puis laisse la suite à un conseiller."""
    config = get_ai_settings(db)
    if not (config.auto_reply and contact.auto_reply and is_configured(config)):
        return
    last = db.scalar(
        select(ContactMessage)
        .where(ContactMessage.contact_id == contact.id)
        .order_by(ContactMessage.created_at.desc(), ContactMessage.id.desc())
        .limit(1)
    )
    if not last or last.sender != "client":
        return
    prompt = contact_prompt(db, contact, config)
    try:
        text = call_provider(config, prompt)[:4096]
        result = engine_call("POST", "/send", {"chatId": contact.whatsapp_id, "message": text})
    except (RuntimeError, WhatsAppError) as exc:
        print("Réponse automatique impossible :", exc)
        return
    save_contact_message(db, contact, result.get("messageId"), "admin", text, datetime.utcnow())
    contact.auto_reply = False
