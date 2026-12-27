import csv
import io
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import HistoryEvent, Invoice, Payment, Plan, Subscriber
from app.schemas import AskRequest, SimulateRequest
from app.services import display_status, metrics, upcoming_expirations

router = APIRouter(prefix="/api", tags=["Rapports"])


@router.get("/journal")
def journal(db: Session = Depends(get_db)):
    events = db.scalars(
        select(HistoryEvent)
        .options(selectinload(HistoryEvent.subscriber))
        .order_by(HistoryEvent.date.desc(), HistoryEvent.id.desc())
    ).all()
    return [
        {"date": event.date, "name": event.subscriber.name, "event": event.event, "subscriber_id": event.subscriber_id}
        for event in events
    ]


@router.get("/reminders")
def reminders(db: Session = Depends(get_db)):
    """Liste les expirations à rappeler dans les 7 jours. Aucun envoi automatique."""
    subscribers = db.scalars(select(Subscriber).order_by(Subscriber.id)).all()
    return [
        {
            "id": item.id,
            "name": item.name,
            "end": item.end_date,
            "reminder": "7 days before",
        }
        for item in upcoming_expirations(subscribers)
    ]


@router.get("/reports/subscribers.csv")
def export_csv(db: Session = Depends(get_db)):
    subscribers = db.scalars(select(Subscriber).order_by(Subscriber.id)).all()
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["id", "name", "email", "phone", "plan", "start", "end", "status"])
    for item in subscribers:
        writer.writerow([item.id, item.name, item.email, item.phone, item.plan, item.start_date, item.end_date, display_status(item)])
    buffer.seek(0)
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=sublytic.csv"},
    )


@router.get("/reports/backup")
def backup(db: Session = Depends(get_db)):
    subscribers = db.scalars(
        select(Subscriber).options(selectinload(Subscriber.history), selectinload(Subscriber.messages))
    ).all()
    return {
        "version": 1,
        "plans": [
            {"name": plan.name, "price": plan.price, "description": plan.description}
            for plan in db.scalars(select(Plan)).all()
        ],
        "subscribers": [
            {
                "id": item.id,
                "name": item.name,
                "email": item.email,
                "phone": item.phone,
                "plan": item.plan,
                "start": item.start_date,
                "end": item.end_date,
                "status": item.status,
                "history": [{"date": event.date, "event": event.event} for event in item.history],
                "messages": [{"from": message.sender, "text": message.text} for message in item.messages],
            }
            for item in subscribers
        ],
        "invoices": [
            {"id": invoice.id, "subscriber": invoice.subscriber_id, "total": invoice.total, "due": invoice.due_date}
            for invoice in db.scalars(select(Invoice)).all()
        ],
        "payments": [
            {
                "id": payment.id,
                "invoice": payment.invoice_id,
                "amount": payment.amount,
                "date": payment.date,
                "method": payment.method,
            }
            for payment in db.scalars(select(Payment)).all()
        ],
    }


@router.post("/admin/simulate")
def simulate(payload: SimulateRequest, db: Session = Depends(get_db)):
    plan = db.get(Plan, payload.plan)
    if not plan:
        raise HTTPException(400, "Formule inconnue")
    revenue = payload.price * payload.count
    gap = (payload.price - plan.price) * payload.count
    return {
        "plan": plan.name,
        "reference_price": plan.price,
        "simulated_price": payload.price,
        "count": payload.count,
        "monthly_revenue": revenue,
        "gap": gap,
        "note": "Simulation uniquement : aucune donnée réelle modifiée.",
    }


@router.post("/ai/ask")
def ask(payload: AskRequest, db: Session = Depends(get_db)):
    question = payload.question.strip()
    if not question:
        raise HTTPException(400, "La question est vide")
    subscribers = db.scalars(select(Subscriber)).all()
    stats = metrics(subscribers)
    basic_churned = sum(1 for item in subscribers if item.plan == "Basic" and display_status(item) == "Churned")
    answer = (
        f"Formation en ligne — Calculated snapshot: {stats['churned']} of {stats['total']} subscribers are churned; "
        f"{basic_churned} churned subscribers are on Basic. Recommendation (demo): review cancellation reasons "
        f"and consider a targeted renewal offer. This is a local template, not an external AI response."
    )
    return {"question": question, "answer": answer, "snapshot": str(date.today())}
