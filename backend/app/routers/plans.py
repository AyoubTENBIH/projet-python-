from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Plan
from app.schemas import PlanUpdate

router = APIRouter(prefix="/api/plans", tags=["Formules"])


@router.get("")
def list_plans(db: Session = Depends(get_db)):
    plans = db.scalars(select(Plan).order_by(Plan.price)).all()
    return [{"name": plan.name, "price": plan.price, "description": plan.description} for plan in plans]


@router.put("/{plan_name}")
def update_plan(plan_name: str, payload: PlanUpdate, db: Session = Depends(get_db)):
    plan = db.get(Plan, plan_name)
    if not plan:
        raise HTTPException(404, "Formule introuvable")
    plan.price = payload.price
    db.commit()
    db.refresh(plan)
    return {"name": plan.name, "price": plan.price, "description": plan.description}
