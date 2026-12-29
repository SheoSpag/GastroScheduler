from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

from app.config import settings

# Up to 40 connections, one per worker thread of the server. Nobody waits for a lock longer than 5 seconds.
_options = {"pool_size": 10, "max_overflow": 30, "pool_timeout": 10, "connect_args": {"connect_timeout": 10, "options": "-c lock_timeout=5000"}}

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    hide_parameters=settings.production,  # the errors that are logged must not include personal data
    **(_options if settings.database_url.get_backend_name() == "postgresql" else {}),
)

# What was saved is still readable after the commit: reading it again could find that someone has just deleted it.
SessionLocal = sessionmaker(autocommit=False, autoflush=False, expire_on_commit=False, bind=engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
