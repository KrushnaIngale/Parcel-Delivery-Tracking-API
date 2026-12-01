from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import relationship

from app.database import Base


class Carrier(Base):
    __tablename__ = "carriers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False, index=True)
    base_rate = Column(Numeric(10, 2), nullable=False)
    per_kg_rate = Column(Numeric(10, 2), nullable=False)
    max_weight_kg = Column(Numeric(10, 2), nullable=False)

    # One carrier can handle many shipments
    shipments = relationship("Shipment", back_populates="carrier")


class Shipment(Base):
    __tablename__ = "shipments"

    id = Column(Integer, primary_key=True, index=True)
    tracking_number = Column(String(50), unique=True, nullable=False, index=True)
    order_id = Column(String(100), unique=True, nullable=False, index=True)
    carrier_id = Column(Integer, ForeignKey("carriers.id"), nullable=False, index=True)
    weight_kg = Column(Numeric(10, 2), nullable=False)
    destination_pin = Column(String(20), nullable=False)
    shipping_cost = Column(Numeric(10, 2), nullable=False)
    current_status = Column(String(30), nullable=False, default="CREATED", index=True)
    expected_delivery = Column(DateTime(timezone=True), nullable=False, index=True)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Link back to the Carrier and forward to all TrackingEvents
    carrier = relationship("Carrier", back_populates="shipments")
    tracking_events = relationship(
        "TrackingEvent",
        back_populates="shipment",
        order_by="TrackingEvent.timestamp",
    )


class TrackingEvent(Base):
    __tablename__ = "tracking_events"

    id = Column(Integer, primary_key=True, index=True)
    shipment_id = Column(Integer, ForeignKey("shipments.id"), nullable=False, index=True)
    status = Column(String(30), nullable=False)
    location = Column(String(150), nullable=False)
    description = Column(String(255), nullable=False)
    timestamp = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )

    # Link back to the parent Shipment
    shipment = relationship("Shipment", back_populates="tracking_events")
