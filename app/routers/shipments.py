import uuid
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models, schemas
from app.database import get_db
from app.schemas import ShipmentStatus

router = APIRouter(prefix="/shipments", tags=["Shipments"])

# Allowed status transitions for the shipment state machine
VALID_TRANSITIONS: dict[ShipmentStatus, set[ShipmentStatus]] = {
    ShipmentStatus.CREATED: {ShipmentStatus.PICKED_UP},
    ShipmentStatus.PICKED_UP: {ShipmentStatus.IN_TRANSIT},
    ShipmentStatus.IN_TRANSIT: {
        ShipmentStatus.OUT_FOR_DELIVERY,
        ShipmentStatus.DELIVERY_FAILED,
    },
    ShipmentStatus.OUT_FOR_DELIVERY: {
        ShipmentStatus.DELIVERED,
        ShipmentStatus.DELIVERY_FAILED,
    },
    ShipmentStatus.DELIVERY_FAILED: {ShipmentStatus.IN_TRANSIT},
    ShipmentStatus.DELIVERED: set(),
}


def generate_tracking_number() -> str:
    """Generate a unique human-readable tracking number like TRK-A1B2C3D4E5."""
    return f"TRK-{uuid.uuid4().hex[:10].upper()}"


@router.post(
    "",
    response_model=schemas.ShipmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_shipment(shipment: schemas.ShipmentCreate, db: Session = Depends(get_db)):
    """Create a new shipment, calculate shipping cost, and record the initial CREATED event."""
    carrier = (
        db.query(models.Carrier)
        .filter(models.Carrier.id == shipment.carrier_id)
        .first()
    )
    if not carrier:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Carrier with id {shipment.carrier_id} not found.",
        )

    if shipment.weight_kg > carrier.max_weight_kg:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Shipment weight ({shipment.weight_kg} kg) exceeds "
                f"carrier '{carrier.name}' max limit ({carrier.max_weight_kg} kg)."
            ),
        )

    shipping_cost = (
        carrier.base_rate + (shipment.weight_kg * carrier.per_kg_rate)
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    tracking_number = generate_tracking_number()

    expected_delivery = shipment.expected_delivery
    if expected_delivery.tzinfo is None:
        expected_delivery = expected_delivery.replace(tzinfo=timezone.utc)
    else:
        expected_delivery = expected_delivery.astimezone(timezone.utc)

    new_shipment = models.Shipment(
        tracking_number=tracking_number,
        order_id=shipment.order_id,
        carrier_id=carrier.id,
        weight_kg=shipment.weight_kg,
        destination_pin=shipment.destination_pin,
        shipping_cost=shipping_cost,
        current_status=ShipmentStatus.CREATED.value,
        expected_delivery=expected_delivery,
    )

    try:
        db.add(new_shipment)
        # Flush assigns new_shipment.id without committing the transaction yet
        db.flush()

        initial_event = models.TrackingEvent(
            shipment_id=new_shipment.id,
            status=ShipmentStatus.CREATED.value,
            location="Origin Hub",
            description="Shipment created and awaiting pickup.",
        )
        db.add(initial_event)
        db.commit()
        db.refresh(new_shipment)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A shipment for order_id '{shipment.order_id}' already exists.",
        )
    except Exception:
        db.rollback()
        raise

    return new_shipment


@router.get("", response_model=list[schemas.ShipmentResponse])
def list_shipments(db: Session = Depends(get_db)):
    """Return all shipments ordered from newest to oldest."""
    return (
        db.query(models.Shipment)
        .order_by(models.Shipment.created_at.desc(), models.Shipment.id.desc())
        .all()
    )


@router.get("/exceptions", response_model=schemas.DelayedShipmentsResponse)
def get_delayed_shipments(db: Session = Depends(get_db)):
    """Find shipments that are past expected_delivery and not yet DELIVERED."""
    now_utc = datetime.now(timezone.utc)
    delayed = (
        db.query(models.Shipment)
        .filter(
            models.Shipment.expected_delivery < now_utc,
            models.Shipment.current_status != ShipmentStatus.DELIVERED.value,
        )
        .order_by(models.Shipment.expected_delivery.asc())
        .all()
    )
    return {
        "total_delayed": len(delayed),
        "shipments": delayed,
    }


@router.get("/{tracking_number}", response_model=schemas.ShipmentResponse)
def get_shipment(tracking_number: str, db: Session = Depends(get_db)):
    """Fetch a single shipment by its tracking number."""
    shipment = (
        db.query(models.Shipment)
        .filter(models.Shipment.tracking_number == tracking_number)
        .first()
    )
    if not shipment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Shipment '{tracking_number}' not found.",
        )
    return shipment


@router.get(
    "/{tracking_number}/events",
    response_model=list[schemas.TrackingEventResponse],
)
def get_shipment_events(tracking_number: str, db: Session = Depends(get_db)):
    """Return all tracking events for a shipment in chronological order."""
    shipment = (
        db.query(models.Shipment)
        .filter(models.Shipment.tracking_number == tracking_number)
        .first()
    )
    if not shipment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Shipment '{tracking_number}' not found.",
        )

    events = (
        db.query(models.TrackingEvent)
        .filter(models.TrackingEvent.shipment_id == shipment.id)
        .order_by(models.TrackingEvent.timestamp.asc(), models.TrackingEvent.id.asc())
        .all()
    )
    return events


@router.patch("/{tracking_number}/status", response_model=schemas.ShipmentResponse)
def update_shipment_status(
    tracking_number: str,
    status_update: schemas.ShipmentStatusUpdate,
    db: Session = Depends(get_db),
):
    """Validate status transition, update shipment, and log a tracking event atomically."""
    shipment = (
        db.query(models.Shipment)
        .filter(models.Shipment.tracking_number == tracking_number)
        .first()
    )
    if not shipment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Shipment '{tracking_number}' not found.",
        )

    current_status = ShipmentStatus(shipment.current_status)
    allowed_next = VALID_TRANSITIONS[current_status]

    if status_update.status not in allowed_next:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Invalid status transition from '{current_status.value}' "
                f"to '{status_update.status.value}'."
            ),
        )

    try:
        shipment.current_status = status_update.status.value
        new_event = models.TrackingEvent(
            shipment_id=shipment.id,
            status=status_update.status.value,
            location=status_update.location,
            description=status_update.description,
        )
        db.add(new_event)
        db.commit()
        db.refresh(shipment)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update shipment status; transaction rolled back.",
        )

    return shipment
