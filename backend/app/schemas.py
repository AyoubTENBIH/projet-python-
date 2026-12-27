from datetime import date
from decimal import Decimal

from pydantic import BaseModel, EmailStr, Field


class HistoryOut(BaseModel):
    date: date
    event: str


class MessageOut(BaseModel):
    from_: str = Field(alias="from")
    text: str

    model_config = {"populate_by_name": True}


class SubscriberCreate(BaseModel):
    name: str
    email: EmailStr
    phone: str
    plan: str
    end: date


class SubscriberManage(BaseModel):
    action: str
    plan: str
    end: date


class SubscriberOut(BaseModel):
    id: int
    name: str
    email: str
    phone: str
    plan: str
    start: date
    end: date
    status: str
    history: list[HistoryOut]
    messages: list[MessageOut]


class PlanOut(BaseModel):
    name: str
    price: Decimal
    description: str


class PlanUpdate(BaseModel):
    price: Decimal = Field(gt=0)


class InvoiceCreate(BaseModel):
    subscriber: int
    total: Decimal = Field(gt=0)
    due: date


class InvoiceOut(BaseModel):
    id: int
    subscriber: int
    subscriber_name: str
    total: Decimal
    due: date
    paid: Decimal
    balance: Decimal
    status: str


class PaymentCreate(BaseModel):
    invoice: int
    amount: Decimal = Field(gt=0)
    method: str = "Espèces"


class PaymentOut(BaseModel):
    id: int
    invoice: int
    subscriber: int
    subscriber_name: str
    amount: Decimal
    date: date
    method: str


class MessageCreate(BaseModel):
    text: str
    sender: str = "admin"


class AskRequest(BaseModel):
    question: str


class SimulateRequest(BaseModel):
    plan: str
    price: Decimal = Field(ge=0)
    count: int = Field(ge=0)
