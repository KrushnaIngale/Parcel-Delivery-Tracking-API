import os
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

# Load environment variables from the .env file in the project root
load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise ValueError("DATABASE_URL is not set in the .env file.")

# Ensure SQLAlchemy 2.1 uses psycopg2 when cloud providers give postgres:// or postgresql://
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg2://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://", 1)

# The engine is the core connection interface to PostgreSQL
engine = create_engine(DATABASE_URL)

# SessionLocal is a factory that creates a new database session for each request
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base is the parent class that all our database table models will inherit from
Base = declarative_base()


def get_db():
    """Provide a database session to an endpoint and close it when done."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
