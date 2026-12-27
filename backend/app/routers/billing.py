from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import Invoice, Payment, Subscriber
from app.schemas import InvoiceCreate, PaymentCreate
from app.services import add_history, invoice_balance, invoice_status, money, today

router = APIRouter(prefix="/api", tags=["Paiements"])
PAYMENT_METHODS = {"Espèces", "Carte", "Virement", "Autre"}


def invoice_to_dict(invoice: Invoice) -> dict:
    paid = invoice.total - invoice_balance(invoice)
    return {
        "id": invoice.id,
        "subscriber": invoice.subscriber_id,
        "subscriber_name": invoice.subscriber.name if invoice.subscriber else "",
        "total": invoice.total,
        "due": invoice.due_date,
        "paid": paid,
        "balance": invoice_balance(invoice),
        "status": invoice_status(invoice),
    }


def payment_to_dict(payment: Payment) -> dict:
    invoice = payment.invoice
    subscriber = invoice.subscriber if invoice else None
    return {
        "id": payment.id,
        "invoice": payment.invoice_id,
        "subscriber": subscriber.id if subscriber else None,
        "subscriber_name": subscriber.name if subscriber else "",
        "amount": payment.amount,
        "date": payment.date,
        "method": payment.method,
    }


def load_invoice(db: Session, invoice_id: int) -> Invoice | None:
    return db.scalar(
        select(Invoice)
        .options(selectinload(Invoice.payments), selectinload(Invoice.subscriber))
        .where(Invoice.id == invoice_id)
    )


@router.get("/invoices")
def list_invoices(db: Session = Depends(get_db)):
    invoices = db.scalars(
        select(Invoice)
        .options(selectinload(Invoice.payments), selectinload(Invoice.subscriber))
        .order_by(Invoice.id)
    ).all()
    return [invoice_to_dict(invoice) for invoice in invoices]


@router.post("/invoices", status_code=201)
def create_invoice(payload: InvoiceCreate, db: Session = Depends(get_db)):
    subscriber = db.get(Subscriber, payload.subscriber)
    if not subscriber:
        raise HTTPException(400, "Abonné introuvable")
    invoice = Invoice(subscriber_id=subscriber.id, total=payload.total, due_date=payload.due, created_at=today())
    db.add(invoice)
    db.commit()
    return invoice_to_dict(load_invoice(db, invoice.id))


@router.get("/payments")
def list_payments(db: Session = Depends(get_db)):
    payments = db.scalars(
        select(Payment)
        .options(selectinload(Payment.invoice).selectinload(Invoice.subscriber))
        .order_by(Payment.id)
    ).all()
    return [payment_to_dict(payment) for payment in payments]


@router.post("/payments", status_code=201)
def create_payment(payload: PaymentCreate, db: Session = Depends(get_db)):
    if payload.method not in PAYMENT_METHODS:
        raise HTTPException(400, "Mode de paiement inconnu")
    invoice = load_invoice(db, payload.invoice)
    if not invoice:
        raise HTTPException(404, "Échéance introuvable")
    balance = invoice_balance(invoice)
    if payload.amount > balance:
        raise HTTPException(400, "Montant invalide ou supérieur au solde")

    payment = Payment(invoice_id=invoice.id, amount=payload.amount, date=today(), method=payload.method)
    db.add(payment)
    db.flush()
    if invoice.subscriber:
        add_history(db, invoice.subscriber, "Paiement : " + money(payload.amount))
    db.commit()
    payment = db.scalar(
        select(Payment)
        .options(selectinload(Payment.invoice).selectinload(Invoice.subscriber))
        .where(Payment.id == payment.id)
    )
    return payment_to_dict(payment)
