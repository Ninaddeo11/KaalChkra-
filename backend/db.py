import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from .schema_v1 import Base as Base

load_dotenv()
# Vercel previews and production, and any Render service, are public hosts.
hosted = os.getenv("VERCEL_ENV") in {"preview", "production"} or bool(
    os.getenv("RENDER")
)
database_url = (
    os.environ["DATABASE_URL"]
    if hosted
    else os.getenv(
        "DATABASE_URL", "postgresql+psycopg://kaal:local@localhost:5432/kaal"
    )
)
for prefix in ("postgres://", "postgresql://"):
    if database_url.startswith(prefix):
        database_url = "postgresql+psycopg://" + database_url[len(prefix) :]
engine = create_engine(
    database_url,
    pool_pre_ping=True,
)
Session = sessionmaker(engine, expire_on_commit=False)
