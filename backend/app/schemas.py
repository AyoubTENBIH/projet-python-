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
    text: str = Field(max_length=4096)
    sender: str = "admin"
    live: bool = False


class TemplateCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    category: str = "reminder"
    message: str = Field(min_length=1, max_length=4096)


class CampaignCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    message: str = Field(min_length=1, max_length=4096)
    type: str = "reminder"
    template_id: int | None = None
    plan: str | None = None
    status: str | None = None
    subscriber_ids: list[int] = []
    contact_ids: list[int] = []


class CampaignLaunch(BaseModel):
    live: bool = False


class ContactCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    phone: str = Field(min_length=8, max_length=40)


class ConversationUpdate(BaseModel):
    summary: str | None = None
    language: str | None = None
    auto_reply: bool | None = None
    opted_out: bool | None = None
    handoff: str | None = None


class AISettingsUpdate(BaseModel):
    provider: str
    model: str = ""
    system_prompt: str = ""
    context_window: int = Field(default=10, ge=2, le=50)
    auto_reply: bool = False
    api_key: str | None = None
    api_base_url: str | None = None


class WebhookEvent(BaseModel):
    event: str
    data: dict


class AskTurn(BaseModel):
    question: str = ""
    answer: str = ""


class AskRequest(BaseModel):
    question: str
    history: list[AskTurn] = []


class SimulateRequest(BaseModel):
    plan: str
    price: Decimal = Field(ge=0)
    count: int = Field(ge=0)
