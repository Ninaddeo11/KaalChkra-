import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from .schema_v1 import Base as Base

load_dotenv()
engine = create_engine(
    os.getenv("DATABASE_URL", "postgresql+psycopg://kaal:local@localhost:5432/kaal"),
    pool_pre_ping=True,
)
Session = sessionmaker(engine, expire_on_commit=False)
