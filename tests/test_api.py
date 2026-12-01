from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy.exc import SQLAlchemyError

from app import models


def create_sample_carrier(client, name="BlueDart", base_rate=50, per_kg_rate=20, max_weight_kg=30):
    response = client.post(
        "/carriers",
        json={
            "name": name,
            "base_rate": base_rate,
            "per_kg_rate": per_kg_rate,
            "max_weight_kg": max_weight_kg,
        },
    )
    assert response.status_code == 201
    return response.json()


def create_sample_shipment(client, carrier_id, order_id="ORD-1001", weight_kg=2.5, hours_from_now=48):
    expected = (datetime.now(timezone.utc) + timedelta(hours=hours_from_now)).isoformat()
    return client.post(
        "/shipments",
        json={
            "order_id": order_id,
            "carrier_id": carrier_id,
            "weight_kg": weight_kg,
            "destination_pin": "560001",
            "expected_delivery": expected,
        },
    )


def test_create_carrier_success(client):
    response = client.post(
        "/carriers",
        json={
            "name": "Delhivery",
            "base_rate": 40,
            "per_kg_rate": 15,
            "max_weight_kg": 25,
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["id"] == 1
    assert data["name"] == "Delhivery"
    assert Decimal(data["base_rate"]) == Decimal("40")
    assert Decimal(data["per_kg_rate"]) == Decimal("15")
    assert Decimal(data["max_weight_kg"]) == Decimal("25")

    list_response = client.get("/carriers")
    assert list_response.status_code == 200
    assert len(list_response.json()) == 1


def test_create_shipment_success(client):
    carrier = create_sample_carrier(client, base_rate=50, per_kg_rate=20, max_weight_kg=30)
    response = create_sample_shipment(client, carrier_id=carrier["id"], order_id="ORD-2001", weight_kg=3)

    assert response.status_code == 201
    data = response.json()
    assert data["tracking_number"].startswith("TRK-")
    assert data["order_id"] == "ORD-2001"
    assert data["current_status"] == "CREATED"
    # 50 + (3 * 20) = 110
    assert Decimal(data["shipping_cost"]) == Decimal("110")


def test_create_shipment_invalid_carrier_id(client):
    response = create_sample_shipment(client, carrier_id=999)
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_create_shipment_negative_weight(client):
    carrier = create_sample_carrier(client)
    response = create_sample_shipment(client, carrier_id=carrier["id"], weight_kg=-2)
    assert response.status_code == 422


def test_create_shipment_exceeds_max_weight(client):
    carrier = create_sample_carrier(client, max_weight_kg=10)
    response = create_sample_shipment(client, carrier_id=carrier["id"], weight_kg=12.5)
    assert response.status_code == 400
    assert "max limit" in response.json()["detail"].lower()


def test_create_shipment_duplicate_order_id(client):
    carrier = create_sample_carrier(client)
    first = create_sample_shipment(client, carrier_id=carrier["id"], order_id="ORD-DUP")
    assert first.status_code == 201

    second = create_sample_shipment(client, carrier_id=carrier["id"], order_id="ORD-DUP")
    assert second.status_code == 409
    assert "already exists" in second.json()["detail"].lower()


def test_valid_status_transitions(client):
    carrier = create_sample_carrier(client)
    shipment = create_sample_shipment(client, carrier_id=carrier["id"]).json()
    trk = shipment["tracking_number"]

    steps = [
        ("PICKED_UP", "Bengaluru Hub", "Picked up by courier."),
        ("IN_TRANSIT", "Hyderabad Hub", "Arrived at sorting facility."),
        ("OUT_FOR_DELIVERY", "Local Hub", "Out for final delivery."),
        ("DELIVERED", "Customer Doorstep", "Delivered and signed."),
    ]

    for new_status, location, description in steps:
        res = client.patch(
            f"/shipments/{trk}/status",
            json={
                "status": new_status,
                "location": location,
                "description": description,
            },
        )
        assert res.status_code == 200
        assert res.json()["current_status"] == new_status


def test_invalid_status_transition(client):
    carrier = create_sample_carrier(client)
    shipment = create_sample_shipment(client, carrier_id=carrier["id"]).json()
    trk = shipment["tracking_number"]

    # Cannot jump directly from CREATED to DELIVERED
    res = client.patch(
        f"/shipments/{trk}/status",
        json={
            "status": "DELIVERED",
            "location": "Destination",
            "description": "Invalid jump",
        },
    )
    assert res.status_code == 400
    assert "invalid status transition" in res.json()["detail"].lower()

    # Confirm status did not change
    get_res = client.get(f"/shipments/{trk}")
    assert get_res.json()["current_status"] == "CREATED"


def test_tracking_history_retrieval(client):
    carrier = create_sample_carrier(client)
    shipment = create_sample_shipment(client, carrier_id=carrier["id"]).json()
    trk = shipment["tracking_number"]

    client.patch(
        f"/shipments/{trk}/status",
        json={
            "status": "PICKED_UP",
            "location": "Origin Hub",
            "description": "Courier picked up parcel.",
        },
    )
    client.patch(
        f"/shipments/{trk}/status",
        json={
            "status": "IN_TRANSIT",
            "location": "Regional Hub",
            "description": "In transit to destination.",
        },
    )

    events_res = client.get(f"/shipments/{trk}/events")
    assert events_res.status_code == 200
    events = events_res.json()
    assert len(events) == 3
    assert [e["status"] for e in events] == ["CREATED", "PICKED_UP", "IN_TRANSIT"]
    assert events[0]["timestamp"] <= events[1]["timestamp"] <= events[2]["timestamp"]


def test_delayed_shipment_detection(client):
    carrier = create_sample_carrier(client)

    # Delayed shipment (expected 10 hours ago, still CREATED)
    delayed = create_sample_shipment(
        client, carrier_id=carrier["id"], order_id="ORD-LATE", hours_from_now=-10
    ).json()

    # Past expected_delivery, but already DELIVERED -> should NOT be flagged
    delivered_past = create_sample_shipment(
        client, carrier_id=carrier["id"], order_id="ORD-DONE", hours_from_now=-5
    ).json()
    trk_done = delivered_past["tracking_number"]
    for s in ["PICKED_UP", "IN_TRANSIT", "OUT_FOR_DELIVERY", "DELIVERED"]:
        client.patch(
            f"/shipments/{trk_done}/status",
            json={"status": s, "location": "Hub", "description": f"Moved to {s}"},
        )

    # On-time shipment (expected 24 hours in the future) -> should NOT be flagged
    create_sample_shipment(
        client, carrier_id=carrier["id"], order_id="ORD-ONTIME", hours_from_now=24
    )

    res = client.get("/shipments/exceptions")
    assert res.status_code == 200
    data = res.json()
    assert data["total_delayed"] == 1
    assert len(data["shipments"]) == 1
    assert data["shipments"][0]["tracking_number"] == delayed["tracking_number"]


def test_missing_shipment_returns_404(client):
    assert client.get("/shipments/TRK-DOESNOTEXIST").status_code == 404
    assert client.get("/shipments/TRK-DOESNOTEXIST/events").status_code == 404
    assert (
        client.patch(
            "/shipments/TRK-DOESNOTEXIST/status",
            json={
                "status": "PICKED_UP",
                "location": "Hub",
                "description": "Test",
            },
        ).status_code
        == 404
    )


def test_transaction_rollback_when_tracking_event_fails(client, db_session, monkeypatch):
    carrier = create_sample_carrier(client)
    shipment = create_sample_shipment(client, carrier_id=carrier["id"]).json()
    trk = shipment["tracking_number"]

    original_add = db_session.add

    def fail_on_tracking_event(obj):
        if isinstance(obj, models.TrackingEvent):
            raise SQLAlchemyError("Simulated database failure while saving tracking event")
        return original_add(obj)

    monkeypatch.setattr(db_session, "add", fail_on_tracking_event)

    res = client.patch(
        f"/shipments/{trk}/status",
        json={
            "status": "PICKED_UP",
            "location": "Hub",
            "description": "Should roll back",
        },
    )
    assert res.status_code == 500

    # Restore db_session.add and verify shipment.current_status was rolled back to CREATED
    monkeypatch.undo()
    db_session.expire_all()
    check_res = client.get(f"/shipments/{trk}")
    assert check_res.status_code == 200
    assert check_res.json()["current_status"] == "CREATED"


def test_blank_whitespace_input_rejected(client):
    res = client.post(
        "/carriers",
        json={
            "name": "   ",
            "base_rate": 50,
            "per_kg_rate": 20,
            "max_weight_kg": 30,
        },
    )
    assert res.status_code == 422


def test_shipping_cost_rounded_to_two_decimals(client):
    carrier = create_sample_carrier(client, base_rate="10.00", per_kg_rate="10.50", max_weight_kg="30")
    res = create_sample_shipment(client, carrier_id=carrier["id"], order_id="ORD-ROUND", weight_kg="2.25")
    assert res.status_code == 201
    # 10.00 + (2.25 * 10.50) = 33.625 -> rounds to 33.63
    assert Decimal(res.json()["shipping_cost"]) == Decimal("33.63")
