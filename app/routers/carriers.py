from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models, schemas
from app.database import get_db

router = APIRouter(prefix="/carriers", tags=["Carriers"])


@router.post(
    "",
    response_model=schemas.CarrierResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_carrier(carrier: schemas.CarrierCreate, db: Session = Depends(get_db)):
    """Create a new shipping carrier with its pricing rates and weight limit."""
    new_carrier = models.Carrier(
        name=carrier.name,
        base_rate=carrier.base_rate,
        per_kg_rate=carrier.per_kg_rate,
        max_weight_kg=carrier.max_weight_kg,
    )
    db.add(new_carrier)
    try:
        db.commit()
        db.refresh(new_carrier)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Carrier '{carrier.name}' already exists.",
        )
    return new_carrier


@router.get("", response_model=list[schemas.CarrierResponse])
def list_carriers(db: Session = Depends(get_db)):
    """Return all registered carriers."""
    return db.query(models.Carrier).order_by(models.Carrier.id).all()
