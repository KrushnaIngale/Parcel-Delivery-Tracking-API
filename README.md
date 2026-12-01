# Parcel & Delivery Tracking API

A beginner-friendly backend API built with **FastAPI**, **PostgreSQL**, and **SQLAlchemy ORM** to manage parcel carriers, shipment creation, shipping cost calculation, status state transitions, chronological tracking history, and delayed-shipment detection.

---

## Tech Stack

- **Python** & **FastAPI**
- **PostgreSQL** & **SQLAlchemy ORM**
- **Pydantic** (request/response validation)
- **Uvicorn** (ASGI server)
- **Pytest** (automated test suite)
- **Swagger UI** (`/docs`)

---

## Database ER Diagram

```mermaid
erDiagram
    carriers ||--o{ shipments : handles
    shipments ||--o{ tracking_events : has

    carriers {
        int id PK
        string name UK
        numeric base_rate
        numeric per_kg_rate
        numeric max_weight_kg
    }

    shipments {
        int id PK
        string tracking_number UK
        string order_id UK
        int carrier_id FK
        numeric weight_kg
        string destination_pin
        numeric shipping_cost
        string current_status
        datetime expected_delivery
        datetime created_at
    }

    tracking_events {
        int id PK
        int shipment_id FK
        string status
        string location
        string description
        datetime timestamp
    }
```

---

## Setup Instructions

1. **Create and activate a virtual environment:**
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

2. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

3. **Create a PostgreSQL database** (for example, `parcel_db`).

4. **Configure environment variables:**
   Copy `.env.example` to `.env` and replace `YOUR_PASSWORD` with your PostgreSQL password:
   ```env
   DATABASE_URL=postgresql+psycopg2://postgres:YOUR_PASSWORD@localhost:5432/parcel_db
   ```

5. **Run the API server:**
   ```powershell
   uvicorn app.main:app --reload
   ```

6. **Open Swagger UI:**
   Visit `http://127.0.0.1:8000/docs` in your browser.

7. **Run the Streamlit frontend (in a second terminal):**
   ```powershell
   streamlit run frontend.py
   ```
   Then open `http://localhost:8501` in your browser.

---

## Example Requests (PowerShell)

### 1. Create a Carrier (`POST /carriers`)
```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/carriers" -Method Post -ContentType "application/json" -Body '{"name": "BlueDart", "base_rate": 50, "per_kg_rate": 20, "max_weight_kg": 30}'
```

### 2. Create a Shipment (`POST /shipments`)
```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/shipments" -Method Post -ContentType "application/json" -Body '{"order_id": "ORD-1001", "carrier_id": 1, "weight_kg": 2.5, "destination_pin": "560001", "expected_delivery": "2026-12-10T18:00:00Z"}'
```

### 3. Update Shipment Status (`PATCH /shipments/{tracking_number}/status`)
```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/shipments/TRK-XXXXXXXXXX/status" -Method Patch -ContentType "application/json" -Body '{"status": "PICKED_UP", "location": "Bengaluru Hub", "description": "Picked up by courier."}'
```

### 4. View Tracking History (`GET /shipments/{tracking_number}/events`)
```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/shipments/TRK-XXXXXXXXXX/events" -Method Get
```

### 5. Check Delayed Shipments (`GET /shipments/exceptions`)
```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/shipments/exceptions" -Method Get
```

---

## Running Tests

Run the full Pytest suite:
```powershell
pytest -v
```
