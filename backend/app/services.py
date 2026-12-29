from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import HistoryEvent, Invoice, Message, Payment, Subscriber


ACTIVE_STATUSES = {"Active", "Expiring", "Reactivated"}


def today() -> date:
    return date.today()


def display_status(subscriber: Subscriber, day: date | None = None) -> str:
    """Calcule le statut affiché, comme dans le frontend."""
    day = day or today()
    if subscriber.status == "Churned":
        return "Churned"
    days_left = (subscriber.end_date - day).days
    if subscriber.status != "Reactivated" and 0 <= days_left <= 7:
        return "Expiring"
    return subscriber.status


def add_history(db: Session, subscriber: Subscriber, event: str, day: date | None = None) -> None:
    db.add(HistoryEvent(subscriber_id=subscriber.id, date=day or today(), event=event))


def invoice_balance(invoice: Invoice) -> Decimal:
    paid = sum((payment.amount for payment in invoice.payments), Decimal("0"))
    balance = invoice.total - paid
    return balance if balance > 0 else Decimal("0")


def invoice_status(invoice: Invoice, day: date | None = None) -> str:
    day = day or today()
    if invoice_balance(invoice) == 0:
        return "Payé"
    if invoice.due_date < day:
        return "En retard"
    return "À payer"


def load_subscriber(db: Session, subscriber_id: int) -> Subscriber | None:
    return db.scalar(
        select(Subscriber)
        .options(selectinload(Subscriber.history), selectinload(Subscriber.messages))
        .where(Subscriber.id == subscriber_id)
    )


def subscriber_to_dict(subscriber: Subscriber) -> dict:
    history = sorted(subscriber.history, key=lambda item: (item.date, item.id))
    messages = sorted(
        (item for item in subscriber.messages if item.status not in {"queued", "cancelled"}),
        key=lambda item: (item.created_at, item.id),
    )
    return {
        "id": subscriber.id,
        "name": subscriber.name,
        "email": subscriber.email,
        "phone": subscriber.phone,
        "plan": subscriber.plan,
        "start": subscriber.start_date,
        "end": subscriber.end_date,
        "status": display_status(subscriber),
        "history": [{"date": item.date, "event": item.event} for item in history],
        "messages": [message_to_dict(item) for item in messages],
    }


def message_to_dict(item: Message) -> dict:
    return {
        "id": item.id,
        "from": item.sender,
        "text": item.text,
        "status": item.status,
        "mode": item.mode,
        "campaign_id": item.campaign_id,
        "created_at": item.created_at,
    }


def metrics(subscribers: list[Subscriber]) -> dict:
    total = len(subscribers)
    churn = sum(1 for item in subscribers if display_status(item) == "Churned")
    active = sum(1 for item in subscribers if display_status(item) in ACTIVE_STATUSES)
    retention = round((total - churn) / total * 100, 1) if total else None
    rate = round(churn / total * 100, 1) if total else None
    return {
        "total": total,
        "active": active,
        "churned": churn,
        "retention": retention if retention is not None else "N/A",
        "churn_rate": rate if rate is not None else "N/A",
    }


def month_series(subscribers: list[Subscriber], months: int) -> list[dict]:
    """Série mensuelle utilisée par Overview et Analytics."""
    end = date(2026, 12, 1)
    result = []
    for index in range(months):
        year = end.year
        month = end.month - (months - 1 - index)
        while month <= 0:
            month += 12
            year -= 1
        key = f"{year}-{month:02d}"
        started = [item for item in subscribers if item.start_date.strftime("%Y-%m") <= key]
        lost = [item for item in started if display_status(item) == "Churned"]
        result.append({
            "month": date(year, month, 1).strftime("%b %y"),
            "key": key,
            "retention": round((len(started) - len(lost)) / len(started) * 100, 1) if started else None,
            "churn": round(len(lost) / len(started) * 100, 1) if started else None,
            "new": sum(1 for item in subscribers if item.start_date.strftime("%Y-%m") == key and item.status != "Reactivated"),
            "lost": sum(1 for item in subscribers if item.end_date.strftime("%Y-%m") == key and display_status(item) == "Churned"),
            "reactivated": sum(1 for item in subscribers if item.start_date.strftime("%Y-%m") == key and item.status == "Reactivated"),
            "active": sum(1 for item in started if display_status(item) in ACTIVE_STATUSES),
        })
    return result


def cohort_rows(subscribers: list[Subscriber], selected: str | None = None) -> list[dict]:
    months = sorted({item.start_date.strftime("%Y-%m") for item in subscribers})
    if selected and selected != "All":
        months = [month for month in months if month == selected]

    rows = []
    for month in months:
        group = [item for item in subscribers if item.start_date.strftime("%Y-%m") == month and item.status != "Reactivated"]
        reactivated = sum(1 for item in subscribers if item.start_date.strftime("%Y-%m") == month and item.status == "Reactivated")
        retention = []
        start = date.fromisoformat(month + "-01")
        for offset in range(4):
            year = start.year
            month_number = start.month + offset
            while month_number > 12:
                month_number -= 12
                year += 1
            key = f"{year}-{month_number:02d}"
            if key > "2026-12" or not group:
                retention.append(None)
                continue
            kept = [
                item for item in group
                if display_status(item) != "Churned" or item.end_date.strftime("%Y-%m") > key
            ]
            retention.append(round(len(kept) / len(group) * 100))
        rows.append({
            "cohort": month,
            "new": len(group),
            "reactivated": reactivated,
            "months": retention,
        })
    return rows


def upcoming_expirations(subscribers: list[Subscriber], days: int = 7) -> list[Subscriber]:
    day = today()
    limit = day + timedelta(days=days)
    return [
        item for item in subscribers
        if display_status(item) != "Churned" and day <= item.end_date <= limit
    ]


def money(value: Decimal | float | int) -> str:
    return f"{Decimal(value):.2f}".replace(".", ",") + " DH"
