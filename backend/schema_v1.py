from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, String, Table
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def key():
    return Column(String, primary_key=True)


def data():
    return Column(JSON().with_variant(JSONB(), "postgresql"), nullable=False)


class Role(Base):
    __tablename__ = "roles"
    id = key()


class User(Base):
    __tablename__ = "users"
    id = key()
    role: Mapped[str] = mapped_column(ForeignKey("roles.id"))
    password: Mapped[str] = mapped_column(String)
    epoch = Column(Integer, default=0)


class Run(Base):
    __tablename__ = "scenario_runs"
    id = key()
    info = data()


class Event(Base):
    __tablename__ = "events"
    id = key()
    run: Mapped[str] = mapped_column(ForeignKey("scenario_runs.id"), index=True)
    timestamp = Column(DateTime(timezone=True), index=True)
    ingest_time = Column(DateTime(timezone=True), index=True)
    info = data()


class Audit(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True)
    actor = Column(String)
    action = Column(String)
    resource = Column(String)
    ts = Column(DateTime(timezone=True), index=True)


class Incident(Base):
    __tablename__ = "incidents"
    id = key()
    run: Mapped[str] = mapped_column(ForeignKey("scenario_runs.id"), index=True)
    info = data()


class Case(Base):
    """Analyst workflow for one incident; see backend/cases.py."""

    __tablename__ = "cases"
    id = key()
    run: Mapped[str] = mapped_column(ForeignKey("scenario_runs.id"), index=True)
    info = data()


class Entity(Base):
    __tablename__ = "entities"
    id = key()
    info = data()


for name in [
    "credentials",
    "devices",
    "access_points",
    "network_assets",
    "external_endpoints",
    "baselines",
]:
    Table(
        name,
        Base.metadata,
        Column("id", ForeignKey("entities.id"), primary_key=True),
        Column("info", JSON),
    )
for name in ["edges", "predictions", "narratives"]:
    Table(
        name,
        Base.metadata,
        Column("id", String, primary_key=True),
        Column("incident", ForeignKey("incidents.id"), index=True),
        Column("info", JSON),
    )
for name in ["topology_mappings", "event_dead_letters"]:
    Table(
        name,
        Base.metadata,
        Column("id", String, primary_key=True),
        Column("info", JSON),
    )
