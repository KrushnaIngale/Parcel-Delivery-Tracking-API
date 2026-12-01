from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import models
from app.database import Base, engine, get_db
from app.routers import carriers, shipments

# Create database tables if they do not exist yet
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Parcel & Delivery Tracking API",
    description="Backend API for managing parcel shipments, tracking events, and delivery exceptions.",
    version="1.0.0",
)

app.include_router(carriers.router)
app.include_router(shipments.router)


@app.get("/")
def health_check(db: Session = Depends(get_db)):
    """Check that the API and PostgreSQL database connection are working."""
    db.execute(text("SELECT 1"))
    return {
        "status": "ok",
        "message": "Parcel & Delivery Tracking API is running and connected to PostgreSQL.",
    }
