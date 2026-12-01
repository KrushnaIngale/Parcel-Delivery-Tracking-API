import os
from datetime import date, datetime, time, timedelta, timezone

import httpx
import streamlit as st

st.set_page_config(
    page_title="Parcel & Delivery Tracking",
    page_icon="📦",
    layout="wide",
)

DEFAULT_API_URL = os.getenv("API_URL", "https://parcel-delivery-tracking-api.onrender.com")
STATUS_OPTIONS = [
    "PICKED_UP",
    "IN_TRANSIT",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
    "DELIVERY_FAILED",
]


def api_request(method: str, base_url: str, path: str, json: dict | None = None):
    """Send an HTTP request to the FastAPI backend and return (ok, data_or_error)."""
    url = f"{base_url.rstrip('/')}{path}"
    try:
        response = httpx.request(method, url, json=json, timeout=30.0)
    except httpx.RequestError as exc:
        return False, f"Could not reach API at {base_url}. Is Uvicorn running? ({exc})"

    if response.status_code < 400:
        return True, response.json()

    try:
        detail = response.json().get("detail", response.text)
    except ValueError:
        detail = response.text
    return False, f"HTTP {response.status_code}: {detail}"


# --- Sidebar: API Connection ---
with st.sidebar:
    st.header("API Connection")
    api_url = st.text_input("FastAPI Base URL", value=DEFAULT_API_URL)
    ok, health = api_request("GET", api_url, "/")
    if ok:
        st.success("Connected to FastAPI + PostgreSQL")
    else:
        st.error("API Disconnected")
        st.caption(health)

st.title("📦 Parcel & Delivery Tracking")
st.caption("Frontend for managing carriers, shipments, tracking history, and delayed deliveries.")

if "active_tracking_number" not in st.session_state:
    st.session_state.active_tracking_number = ""

tab_carriers, tab_create, tab_track, tab_exceptions = st.tabs(
    ["1. Carriers", "2. Create Shipment", "3. Track & Update Status", "4. Delayed Shipments"]
)

# --- Tab 1: Carriers ---
with tab_carriers:
    st.subheader("Registered Carriers")
    ok, carriers_data = api_request("GET", api_url, "/carriers")
    if ok:
        if carriers_data:
            st.dataframe(carriers_data, use_container_width=True, hide_index=True)
        else:
            st.info("No carriers registered yet. Add one below.")
    else:
        st.error(carriers_data)
        carriers_data = []

    st.divider()
    st.subheader("Add a New Carrier")
    with st.form("create_carrier_form", clear_on_submit=True):
        col1, col2 = st.columns(2)
        name = col1.text_input("Carrier Name", placeholder="e.g. BlueDart")
        max_weight_kg = col2.number_input("Max Weight (kg)", min_value=0.1, value=30.0, step=1.0)
        base_rate = col1.number_input("Base Rate", min_value=0.0, value=50.0, step=5.0)
        per_kg_rate = col2.number_input("Per-kg Rate", min_value=0.0, value=20.0, step=5.0)
        submitted = st.form_submit_button("Create Carrier")

        if submitted:
            payload = {
                "name": name,
                "base_rate": base_rate,
                "per_kg_rate": per_kg_rate,
                "max_weight_kg": max_weight_kg,
            }
            ok, res = api_request("POST", api_url, "/carriers", json=payload)
            if ok:
                st.success(f"Carrier '{res['name']}' created (ID: {res['id']}).")
                st.rerun()
            else:
                st.error(res)

# --- Tab 2: Create Shipment ---
with tab_create:
    st.subheader("Create a New Shipment")
    if not carriers_data:
        st.warning("Create at least one carrier in the Carriers tab first.")
    else:
        carrier_map = {
            f"{c['name']} (ID {c['id']} | Base: {c['base_rate']} + {c['per_kg_rate']}/kg | Max: {c['max_weight_kg']} kg)": c
            for c in carriers_data
        }
        selected_label = st.selectbox("Select Carrier", options=list(carrier_map.keys()))
        selected_carrier = carrier_map[selected_label]

        with st.form("create_shipment_form"):
            col1, col2 = st.columns(2)
            order_id = col1.text_input("Order ID", placeholder="e.g. ORD-1001")
            destination_pin = col2.text_input("Destination PIN", placeholder="e.g. 560001")
            weight_kg = col1.number_input("Weight (kg)", min_value=0.01, value=2.5, step=0.5)

            default_dt = datetime.now(timezone.utc) + timedelta(days=2)
            delivery_date = col2.date_input("Expected Delivery Date (UTC)", value=default_dt.date())
            delivery_time = col2.time_input("Expected Delivery Time (UTC)", value=time(18, 0))

            est_cost = float(selected_carrier["base_rate"]) + (
                weight_kg * float(selected_carrier["per_kg_rate"])
            )
            st.info(f"Estimated Shipping Cost: **{est_cost:.2f}**")

            submitted = st.form_submit_button("Create Shipment")
            if submitted:
                expected_dt = datetime.combine(delivery_date, delivery_time, tzinfo=timezone.utc)
                payload = {
                    "order_id": order_id,
                    "carrier_id": selected_carrier["id"],
                    "weight_kg": weight_kg,
                    "destination_pin": destination_pin,
                    "expected_delivery": expected_dt.isoformat(),
                }
                ok, res = api_request("POST", api_url, "/shipments", json=payload)
                if ok:
                    st.session_state.active_tracking_number = res["tracking_number"]
                    st.success(f"Shipment created! Tracking Number: **{res['tracking_number']}**")
                    st.json(res)
                else:
                    st.error(res)

# --- Tab 3: Track & Update Status ---
with tab_track:
    st.subheader("Track Shipment & Update Status")

    ok_all, all_shipments = api_request("GET", api_url, "/shipments")
    if ok_all and all_shipments:
        with st.expander("All Shipments (newest first)", expanded=False):
            st.dataframe(all_shipments, use_container_width=True, hide_index=True)

        tracking_options = [""] + [
            f"{s['tracking_number']} — {s['order_id']} ({s['current_status']})"
            for s in all_shipments
        ]
        selected_option = st.selectbox("Quick-select a shipment", options=tracking_options)
        if selected_option:
            st.session_state.active_tracking_number = selected_option.split(" — ")[0]

    tracking_input = st.text_input(
        "Tracking Number",
        value=st.session_state.active_tracking_number,
        placeholder="e.g. TRK-A1B2C3D4E5",
    ).strip()

    if tracking_input:
        st.session_state.active_tracking_number = tracking_input
        ok_ship, ship_data = api_request("GET", api_url, f"/shipments/{tracking_input}")

        if not ok_ship:
            st.error(ship_data)
        else:
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Current Status", ship_data["current_status"])
            m2.metric("Order ID", ship_data["order_id"])
            m3.metric("Shipping Cost", ship_data["shipping_cost"])
            m4.metric("Weight (kg)", ship_data["weight_kg"])

            st.caption(
                f"Destination PIN: **{ship_data['destination_pin']}** | "
                f"Expected Delivery (UTC): **{ship_data['expected_delivery']}**"
            )

            st.markdown("#### Chronological Tracking History")
            ok_ev, events_data = api_request("GET", api_url, f"/shipments/{tracking_input}/events")
            if ok_ev:
                st.dataframe(events_data, use_container_width=True, hide_index=True)
            else:
                st.error(events_data)

            st.divider()
            st.markdown("#### Update Shipment Status")
            if ship_data["current_status"] == "DELIVERED":
                st.info("This shipment is already DELIVERED (terminal state).")
            else:
                with st.form("update_status_form", clear_on_submit=True):
                    col1, col2 = st.columns(2)
                    new_status = col1.selectbox("Next Status", options=STATUS_OPTIONS)
                    location = col2.text_input("Location", placeholder="e.g. Bengaluru Hub")
                    description = st.text_input(
                        "Description", placeholder="e.g. Arrived at sorting facility."
                    )
                    update_btn = st.form_submit_button("Update Status")

                    if update_btn:
                        payload = {
                            "status": new_status,
                            "location": location,
                            "description": description,
                        }
                        ok_upd, upd_res = api_request(
                            "PATCH", api_url, f"/shipments/{tracking_input}/status", json=payload
                        )
                        if ok_upd:
                            st.success(f"Status updated to **{upd_res['current_status']}**.")
                            st.rerun()
                        else:
                            st.error(upd_res)

# --- Tab 4: Delayed Shipments ---
with tab_exceptions:
    st.subheader("Delayed Shipments (Exceptions)")
    if st.button("Refresh Delayed Shipments"):
        st.rerun()

    ok_exc, exc_data = api_request("GET", api_url, "/shipments/exceptions")
    if ok_exc:
        st.metric("Total Delayed Shipments", exc_data["total_delayed"])
        if exc_data["shipments"]:
            st.dataframe(exc_data["shipments"], use_container_width=True, hide_index=True)
        else:
            st.success("No delayed shipments right now.")
    else:
        st.error(exc_data)
