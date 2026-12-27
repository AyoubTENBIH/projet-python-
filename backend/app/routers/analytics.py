from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import Invoice, Payment, Plan, Subscriber
from app.services import (
    cohort_rows,
    display_status,
    invoice_balance,
    metrics,
    month_series,
    upcoming_expirations,
)

router = APIRouter(prefix="/api/analytics", tags=["Analyses"])


def all_subscribers(db: Session) -> list[Subscriber]:
    return list(db.scalars(select(Subscriber).order_by(Subscriber.id)).all())


def subscriber_light(subscriber: Subscriber) -> dict:
    return {
        "id": subscriber.id,
        "name": subscriber.name,
        "plan": subscriber.plan,
        "end": subscriber.end_date,
        "status": display_status(subscriber),
    }


@router.get("/overview")
def overview(period: int = Query(6, ge=3, le=12), db: Session = Depends(get_db)):
    subscribers = all_subscribers(db)
    plans = db.scalars(select(Plan).order_by(Plan.price)).all()
    stats = metrics(subscribers)
    return {
        "metrics": stats,
        "series": month_series(subscribers, period),
        "distribution": [
            {"name": plan.name, "value": sum(1 for item in subscribers if item.plan == plan.name)}
            for plan in plans
        ],
        "expirations": [subscriber_light(item) for item in upcoming_expirations(subscribers)],
        "insight": f"{stats['churned']} abonnés sont résiliés sur {len(subscribers)}.",
    }


@router.get("/cohorts")
def cohorts(month: str = "All", db: Session = Depends(get_db)):
    return cohort_rows(all_subscribers(db), month)


@router.get("/expirations")
def expirations(days: int = Query(7, ge=1, le=60), db: Session = Depends(get_db)):
    rows = upcoming_expirations(all_subscribers(db), days)
    return [subscriber_light(item) for item in rows]


@router.get("/summary")
def admin_summary(db: Session = Depends(get_db)):
    subscribers = all_subscribers(db)
    payments = db.scalars(select(Payment)).all()
    invoices = db.scalars(select(Invoice).options(selectinload(Invoice.payments))).all()
    return {
        "received": sum((payment.amount for payment in payments), Decimal("0")),
        "balance_due": sum((invoice_balance(invoice) for invoice in invoices), Decimal("0")),
        "expiring_7_days": len(upcoming_expirations(subscribers)),
        "subscribers": len(subscribers),
        "active": sum(1 for item in subscribers if display_status(item) != "Churned"),
    }
