from datetime import datetime
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class ShipmentStatus(str, Enum):
    CREATED = "CREATED"
    PICKED_UP = "PICKED_UP"
    IN_TRANSIT = "IN_TRANSIT"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
    DELIVERED = "DELIVERED"
    DELIVERY_FAILED = "DELIVERY_FAILED"


# --- Carrier Schemas ---

class CarrierCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(..., min_length=1, max_length=100)
    base_rate: Decimal = Field(..., ge=0)
    per_kg_rate: Decimal = Field(..., ge=0)
    max_weight_kg: Decimal = Field(..., gt=0)


class CarrierResponse(BaseModel):
    id: int
    name: str
    base_rate: Decimal
    per_kg_rate: Decimal
    max_weight_kg: Decimal

    model_config = ConfigDict(from_attributes=True)


# --- Tracking Event Schemas ---

class TrackingEventResponse(BaseModel):
    id: int
    shipment_id: int
    status: ShipmentStatus
    location: str
    description: str
    timestamp: datetime

    model_config = ConfigDict(from_attributes=True)


# --- Shipment Schemas ---

class ShipmentCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    order_id: str = Field(..., min_length=1, max_length=100)
    carrier_id: int = Field(..., gt=0)
    weight_kg: Decimal = Field(..., gt=0)
    destination_pin: str = Field(..., min_length=3, max_length=20)
    expected_delivery: datetime


class ShipmentStatusUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    status: ShipmentStatus
    location: str = Field(..., min_length=1, max_length=150)
    description: str = Field(..., min_length=1, max_length=255)


class ShipmentResponse(BaseModel):
    id: int
    tracking_number: str
    order_id: str
    carrier_id: int
    weight_kg: Decimal
    destination_pin: str
    shipping_cost: Decimal
    current_status: ShipmentStatus
    expected_delivery: datetime
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# --- Exception Detection Schema ---

class DelayedShipmentsResponse(BaseModel):
    total_delayed: int
    shipments: list[ShipmentResponse]
