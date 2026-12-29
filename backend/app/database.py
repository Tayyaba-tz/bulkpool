from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from .core.config import settings

DATABASE_URL = settings.database_url
if DATABASE_URL.startswith("sqlite"):
    connect_args = {"check_same_thread": False}
elif "-pooler." in DATABASE_URL:  # Neon's pooled address: no server-side prepared statements
    connect_args = {"prepare_threshold": None}
else:
    connect_args = {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True, pool_recycle=300)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

class Base(DeclarativeBase):
    pass

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
